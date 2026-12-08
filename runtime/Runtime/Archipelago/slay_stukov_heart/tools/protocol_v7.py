"""Explicit staged-Payload recipe for compact products packets and bounded replay.

No SC2/API execution. Native dispatch is not treated as an acknowledgement.
"""
from pathlib import Path
import ast
import hashlib
import json
import re

FORMAL = Path(r'C:/Program Files (x86)/StarCraft II/Slay the StarCraft v1.3.0/Payload')


def galaxy_parser_lines(count, retired):
    """The sole parser source used by this recipe and the native generator."""
    return [
        'bool APSH_ProductsConfig_Func(bool testConds, bool runActions) {',
        '    int player;', '    int i;', '    int level;', '    int derived;',
        '    bool enabled;', '    string message;', '    string word;',
        '    string version;', '    string payload;',
        '    int[' + str(count) + '] values;',
        '    if (!runActions) { return true; }',
        '    message = EventChatMessage(false);',
        '    if (StringWord(message, 1) != "?SlayStukovHeartProducts") { return true; }',
        '    version = StringWord(message, 2);',
        '    payload = StringWord(message, 3);',
        '    if (version == "3") {',
        '        if (StringWord(message, 4) != "" || StringLength(payload) != ' + str(count) + ') { return true; }',
        '    }', '    else {',
        '        if (version != "2" || StringWord(message, ' + str(count + 3) + ') != "") { return true; }',
        '    }',
        '    i = 0;', '    enabled = false;',
        '    while (i < ' + str(count) + ') {',
        '        if (version == "3") {',
        '            word = StringSub(payload, i + 1, i + 1);',
        '        }', '        else {',
        '            word = StringWord(message, i + 3);',
        '        }',
        '        if (word != "0" && word != "1" && word != "2" && word != "3") { return true; }',
        '        values[i] = StringToInt(word);',
        *['        if (i == ' + str(i) + ') { values[i] = 0; }' for i in retired],
        '        if (values[i] > 0) { enabled = true; }',
        '        i = i + 1;', '    }',
    ]


NATIVE_COMMAND = '''def native_command(s, ctx, mid=None):
    from slay_run_options import disabled_items
    values = product_levels(s._logic_owned_item_counts(ctx), disabled=disabled_items(s, ctx),
                            config=getattr(ctx, 'slay_config', {}))
    if len(values) != 108 or any(value not in (0, 1, 2, 3) for value in values):
        raise ValueError('Stukov product packet must contain exactly 108 base4 digits')
    return COMMAND + ' 3 ' + ''.join(map(str, values))


'''


SYNC = '''async def sync(bot):
    """Dispatch the actual vector with three bounded replays; no native ack claimed."""
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):return
    from worlds.sc2 import slay_the_starcraft as s
    from slay_performance import read_scope
    if not s.enabled(bot.ctx) or not s.state_ready(bot.ctx):return
    import time
    now = time.monotonic()
    build_signature = (getattr(bot.ctx, 'slay_item_revision', 0), repr(getattr(bot.ctx, 'slay_config', {})))
    if build_signature != getattr(bot, 'slay_stukov_heart_products_build_signature', None):
        bot.slay_stukov_heart_products_build_signature = build_signature
        bot.slay_stukov_heart_products_build_failures = 0
        bot.slay_stukov_heart_products_build_retry_after = 0.0
    if getattr(bot, 'slay_stukov_heart_products_build_failures', 0) >= 3:return
    if now < getattr(bot, 'slay_stukov_heart_products_build_retry_after', 0):return
    try:
        with read_scope(bot.ctx):command = native_command(s, bot.ctx, bot.mission_id)
    except Exception:
        # Packet construction has no dispatch side effects. Defer its next
        # attempt, but do not cache a revision or claim a native receipt.
        bot.slay_stukov_heart_products_build_failures += 1
        bot.slay_stukov_heart_products_build_retry_after = time.monotonic() + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Stukov product packet construction failed; bounded retry pending')
        return
    bot.slay_stukov_heart_products_build_failures = 0
    bot.slay_stukov_heart_products_build_retry_after = 0.0
    if command != getattr(bot, 'slay_stukov_heart_products_pending_command', None):
        bot.slay_stukov_heart_products_pending_command = command
        bot.slay_stukov_heart_products_first_sent_at = None
        bot.slay_stukov_heart_products_replays = 0
        bot.slay_stukov_heart_products_send_failures = 0
        bot.slay_stukov_heart_products_retry_after = 0.0
    if getattr(bot, 'slay_stukov_heart_products_send_failures', 0) >= 3:return
    if now < getattr(bot, 'slay_stukov_heart_products_retry_after', 0):return
    first_sent = getattr(bot, 'slay_stukov_heart_products_first_sent_at', None)
    replays = getattr(bot, 'slay_stukov_heart_products_replays', 0)
    if first_sent is not None and (replays >= 3 or now < first_sent + (0.5, 2.0, 5.0)[replays]):return
    try:
        await bot.chat_send(command)
    except Exception:
        bot.slay_stukov_heart_products_send_failures += 1
        bot.slay_stukov_heart_products_retry_after = time.monotonic() + 2.0
        __import__('logging').getLogger('Starcraft2').exception('Stukov product dispatch failed; bounded retry pending')
        if bot.slay_stukov_heart_products_send_failures >= 3:
            __import__('logging').getLogger('Starcraft2').error('Stukov product dispatch stopped after three failures for this vector')
        return
    if first_sent is None:
        bot.slay_stukov_heart_products_first_sent_at = time.monotonic()
        attempt = 1
    else:
        bot.slay_stukov_heart_products_replays = replays + 1
        attempt = replays + 2
    bot.slay_stukov_heart_products_command = command
    # Compatibility bookkeeping records a dispatch, never a native receipt.
    bot.slay_stukov_heart_products_revision = getattr(bot.ctx, 'slay_item_revision', 0)
    bot.slay_stukov_heart_products_retry_after = 0.0
    __import__('logging').getLogger('Starcraft2').info('Stukov product vector dispatched (%d/4); native receipt not measured', attempt)


'''


def function_replace(text, name, replacement, next_name):
    start = text.index('def ' + name + '(')
    if text[max(0, start - 6):start] == 'async ':start -= 6
    end = text.index('def ' + next_name + '(', start)
    if text[max(0, end - 6):end] == 'async ':end -= 6
    return text[:start] + replacement + text[end:]


def apply(payload, allow_formal=False):
    payload = Path(payload).resolve()
    if payload == FORMAL.resolve() and not allow_formal:
        raise ValueError('Use an isolated Payload candidate')
    module = payload / 'slay_stukov_heart'
    products_path = module / 'products.json'
    products = json.loads(products_path.read_text('utf-8-sig'))
    count = len(products['protocol_order'])
    assert count == 108, 'Protocol registry must remain the committed 108 entries'
    retired = [i for i, name in enumerate(products['protocol_order']) if products['items'][name].get('retired_production')]
    products['protocol_version'] = 3
    products_path.write_text(json.dumps(products, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    metadata_generator = module / 'build_products.py'
    if metadata_generator.is_file():
        source = metadata_generator.read_text('utf-8-sig')
        source, changed = re.subn(r"(protocol='SlayStukovHeartProducts',protocol_version=)[23](,commander='stukov')", r'\g<1>3\2', source)
        assert changed == 1, 'Unknown product metadata version declaration'
        metadata_generator.write_text(source, 'utf-8')
    runtime_path = payload / 'slay_stukov_heart_products.py'
    runtime = runtime_path.read_text('utf-8-sig')
    runtime = function_replace(runtime, 'native_command', NATIVE_COMMAND, 'related_product_names')
    runtime = function_replace(runtime, 'sync', SYNC, '_family')
    ast.parse(runtime)
    runtime_path.write_text(runtime, 'utf-8')
    native_path = module / 'integration/APStukovHeartProducts.galaxy'
    native = native_path.read_text('utf-8-sig')
    start = native.index('bool APSH_ProductsConfig_Func(')
    body_start = native.index('    player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, -1);', start)
    body = native[body_start:]
    parser = '\n'.join(galaxy_parser_lines(count, retired)) + '\n'
    native = native[:start] + parser + body
    assert native[native.index('    player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, -1);', start):] == body
    native_path.write_text(native, 'utf-8')
    generator = module / 'tools/build_products_native.py'
    text = generator.read_text('utf-8-sig')
    old_start = "    galaxy+=['    return spawned;','}',\n        'bool APSH_ProductsConfig_Func("
    if old_start in text:
        start = text.index(old_start)
        end = text.index("    galaxy+=['        if (enabled)", start)
        replacement = ("    galaxy+=['    return spawned;','}']\n"
                       "    from protocol_v7 import galaxy_parser_lines\n"
                       "    galaxy+=galaxy_parser_lines(COUNT,[INDEX[n] for n,r in ROWS.items() if r.get('retired_production')])\n"
                       "    galaxy+=['    player = PlayerGroupNextPlayer(lib5BD4895D_gv_aP_Core_affectedPlayers, -1);','    while (player >= 0) {']\n")
        text = text[:start] + replacement + text[end:]
    else:
        assert 'galaxy+=galaxy_parser_lines(COUNT,' in text, 'Unknown native parser generator'
    old = "str(COUNT)+' values>'"
    new = "str(COUNT)+' base4 digits>'"
    assert old in text or new in text, 'Unknown native manifest protocol declaration'
    text = text.replace(old, new)
    ast.parse(text)
    generator.write_text(text, 'utf-8')
    destination = module / 'tools/protocol_v7.py'
    if destination.resolve() != Path(__file__).resolve():destination.write_bytes(Path(__file__).read_bytes())
    interface_path = module / 'integration/native-products-interface.json'
    interface = json.loads(interface_path.read_text('utf-8-sig'))
    interface['protocol_version'] = 3
    interface['protocol'] = '?SlayStukovHeartProducts 3 <108 base4 digits>'
    interface_path.write_text(json.dumps(interface, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    evidence = {'status':'source fixed', 'protocol_version':3, 'legacy_version_accepted':2,
                'value_count':count, 'packet_ascii_characters':len('?SlayStukovHeartProducts 3 ' + '0' * count),
                'apply_body_sha256':hashlib.sha256(body.encode('utf-8')).hexdigest(),
                'successful_dispatch_limit':4, 'replay_delays_seconds':[0.5,2.0,5.0],
                'send_exception_limit_per_vector':3, 'send_exception_backoff_seconds':2,
                'native_ack_implemented':False,'runtime_root_cause_measured':False,
                'editor_accepted':False,'packaged_runtime_passed':False}
    (module / 'integration/protocol-v7-evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf-8')
    return evidence


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--payload', required=True)
    args = parser.parse_args()
    print(json.dumps(apply(args.payload), ensure_ascii=False, indent=2))
