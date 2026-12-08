"""Display-only save names; source references live alongside the language pools."""
from pathlib import Path
import json,secrets

def random_name():
    from slay_zhcn import LANGUAGE
    pools=json.loads(Path(__file__).with_name('slay_run_names.json').read_text(encoding='utf-8'))
    return secrets.choice(pools['enUS' if LANGUAGE=='enUS' else 'zhCN'])
