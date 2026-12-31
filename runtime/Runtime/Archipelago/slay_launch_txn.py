"""Take back the route branch a launch committed while it is still only preparing.

`play_mission()` commits the battle node before the launch task exists: the route
view, the SC2 world and every rules wrapper read the committed branch while the
map files and the hotkey profile are still being prepared. That preparation can
be cancelled (or fail) minutes before any battle receipt is allocated, so the
commit is wrapped in a transaction:

* `capture()` snapshots the state the commit is about to change, but only for a
  *new* battle node. Re-entering the battle already on the route keeps its lock,
  so it never gets a transaction.
* `seal()` is called at the launch boundary (`slay_launch_cancel_token=None`,
  immediately before `begin_attempt()`). From then on the battle owns the branch:
  cancellation, connection errors, SC2 exits and native restarts never roll back.
* `rollback_launch_commit()` restores the snapshot when the launch task ends
  before that boundary, whatever the reason (user cancel, hotkey profile error,
  map preparation error). It runs inside the launch task, so the route frame
  rebuilt after the task finishes already sees the restored branch.
"""
import copy
import logging

LOG = logging.getLogger('Starcraft2')

# The rules wrappers refuse every other room type before committing.
_BATTLE_ROOMS = (None, '', 'battle')
# ctx attributes the commit wrappers write besides slay_state.
_TRACKED_ATTRS = ('difficulty_override', 'slay_state_loaded')
# ctx.slay_config keys the commit wrappers add (slay_expedition.checkpoint_plan).
_TRACKED_CONFIG = ('checkpoint_rewards', 'checkpoint_reward_version')


class _Missing:
    __slots__ = ()

    def __repr__(self):
        return '<missing>'


MISSING = _Missing()


class LaunchCommitTransaction:
    """Pre-commit snapshot that may still be restored until the battle boundary."""

    __slots__ = ('mission_id', 'rules', 'state', 'attrs', 'config', 'sealed')

    def __init__(self, mission_id, rules, state, attrs, config):
        self.mission_id = int(mission_id)
        self.rules = rules
        self.state = state
        self.attrs = attrs
        self.config = config
        self.sealed = False

    def seal(self):
        """The battle owns the branch from here on; drop the snapshot for good."""
        if self.sealed:
            return False
        self.sealed = True
        self.state = self.attrs = self.config = None
        return True

    def __repr__(self):
        return f'<LaunchCommitTransaction mission={self.mission_id} sealed={self.sealed}>'


def capture(rules, ctx, mission_id):
    """Snapshot the state a new battle commit is about to change, else None."""
    try:
        if not _new_battle_commit(rules, ctx, mission_id):
            return None
        return LaunchCommitTransaction(mission_id, rules, copy.deepcopy(rules.state(ctx)),
                                       _read_attrs(ctx), _read_config(ctx))
    except Exception:
        # Rollback protection is best effort; it must never block a launch.
        LOG.exception('Could not snapshot the journey before committing mission %s', mission_id)
        return None


def rollback_launch_commit(transaction, ctx):
    """Undo a commit whose launch ended before the battle boundary. Never raises."""
    if transaction is None or transaction.sealed or transaction.state is None:
        return False
    state, attrs, config = transaction.state, transaction.attrs, transaction.config
    # One shot: a later failure in the same teardown must not restore twice.
    transaction.sealed = True
    transaction.state = transaction.attrs = transaction.config = None
    try:
        _restore(ctx, state, attrs, config)
    except Exception:
        LOG.exception('Could not restore the journey after the cancelled launch of mission %s',
                      transaction.mission_id)
        return False
    LOG.info('Mission %s launch ended before the battle; restored the previous route branch.',
             transaction.mission_id)
    _invalidate(ctx)
    saved = _persist(transaction.rules, ctx)
    _refresh(transaction.rules, ctx)
    return saved is not False


def _new_battle_commit(rules, ctx, mission_id):
    if not rules.enabled(ctx) or not rules.state_ready(ctx):
        return False
    if (rules.node(ctx, int(mission_id)) or {}).get('room_type') not in _BATTLE_ROOMS:
        return False
    state = rules.state(ctx)
    if rules.endless_mode(ctx):
        current = (state.get('endless') or {}).get('selected')
    else:
        chosen = state.get('chosen') or []
        current = chosen[-1] if chosen else None
    # Retrying the battle already on the route keeps its lock: it is not a new branch.
    return current is None or int(current) != int(mission_id)


def _read_attrs(ctx):
    attrs = {}
    for name in _TRACKED_ATTRS:
        attrs[name] = copy.deepcopy(getattr(ctx, name)) if hasattr(ctx, name) else MISSING
    return attrs


def _read_config(ctx):
    config = getattr(ctx, 'slay_config', None)
    if not isinstance(config, dict):
        return {}
    return {key: copy.deepcopy(config[key]) if key in config else MISSING for key in _TRACKED_CONFIG}


def _restore(ctx, state, attrs, config):
    ctx.slay_state = state
    for name, value in (attrs or {}).items():
        if value is MISSING:
            try:
                delattr(ctx, name)
            except AttributeError:
                pass
        else:
            setattr(ctx, name, value)
    current = getattr(ctx, 'slay_config', None)
    if isinstance(current, dict):
        for key, value in (config or {}).items():
            if value is MISSING:
                current.pop(key, None)
            else:
                current[key] = value


def _invalidate(ctx):
    cache = getattr(ctx, '_slay_read_cache', None)
    if isinstance(cache, dict):
        cache.clear()
    try:
        import slay_performance
        invalidate = getattr(slay_performance, 'invalidate', None)
        if invalidate is not None:
            invalidate(ctx)
    except Exception:
        LOG.exception('Could not invalidate cached journey reads after a cancelled launch')


def _persist(rules, ctx):
    try:
        saved = rules._persist_state(ctx)
    except Exception:
        LOG.exception('Could not persist the journey state restored after a cancelled launch')
        saved = False
    if saved is False:
        LOG.error('The cancelled launch was undone in memory, but the journey file was not written.')
        _notify(ctx, 'Journey state not saved', '旅程状态未能保存',
                'The cancelled launch was undone, but the journey file could not be written. '
                'Restart the client before continuing.',
                '已撤销取消的启动，但旅程存档未能写入磁盘。请重启客户端后再继续。')
    return saved


def _refresh(rules, ctx):
    refresh = getattr(rules, '_request_live_item_refresh', None)
    if refresh is None:
        return
    try:
        refresh(ctx)
    except Exception:
        LOG.exception('Could not refresh live items after a cancelled launch')


def _notify(ctx, title_en, title_zh, body_en, body_zh):
    notice = getattr(ctx, 'gui_error', None)
    if notice is None:
        return
    try:
        from slay_expedition import lang
        title, body = lang(title_en, title_zh), lang(body_en, body_zh)
    except Exception:
        title, body = title_zh, body_zh
    try:
        notice(title, body)
    except Exception:
        LOG.exception('Could not report the failed journey restore')
