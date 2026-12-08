"""Explicit Dehaka display locale. Canonical IDs and saved values stay untouched."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json

def english():
    import slay_zhcn
    return slay_zhcn.LANGUAGE != 'zhCN'

@lru_cache(maxsize=1)
def phrases():
    return json.loads(Path(__file__).with_name('slay_dehaka_phrases.json').read_text('utf-8'))

def L(text):
    return phrases().get(text,text) if english() else text

def F(template,*args):
    return L(template).format(*args)

def localized(row):
    if not english():return deepcopy(row)
    if isinstance(row,list):return [localized(v) for v in row]
    if not isinstance(row,dict):return row
    result={k:localized(v) for k,v in row.items()}
    for key,value in row.items():
        if key.endswith('_en'):result[key[:-3]]=deepcopy(value)
    if 'name_en' in row:result['name_zh']=row['name_en']
    return result
