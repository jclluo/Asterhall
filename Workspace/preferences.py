"""Per-run CLI choices. Never persist options in a provider's own profile."""
import json
import profiles
import re
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

EFFORTS = (
    ('low','medium','high','xhigh','max','ultra'),
    ('low','medium','high','xhigh','max'),
    ('low','medium','high','xhigh','max'),
    ('off','low','high','max'),
)
MODELS = (
    ['gpt-6.3-astra','gpt-6.2-sol','gpt-6.2-astra','gpt-6.1-terra','gpt-6-astra','gpt-6-sol','gpt-6-luna','gpt-5.5'],
    ['gemini-4-argon-medium','gemini-4-argon-high','gemini-4-argon-low','gemini-4-neon','gemini-3.7-flash-high'],
    ['opus','sonnet','haiku'],
    ['deepseek-flash','deepseek-v4-pro'],
)
DEFAULTS = (('','high'),('',''),('opus','high'),('',''))
def default(i):
    i=profiles.provider(i)
    return dict(model=DEFAULTS[i][0],effort=DEFAULTS[i][1])

def validate(i,settings):
    if type(i)!=int or i not in profiles.SLOTS or not isinstance(settings,dict):
        raise ValueError('Select an agent.')
    i=profiles.provider(i)
    model, effort = settings.get('model'), settings.get('effort')
    if not isinstance(model,str) or (model and not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,95}',model)):
        raise ValueError('Enter a model ID without spaces or flags.')
    if effort!='' and effort not in EFFORTS[i]:
        raise ValueError('Select an available thinking effort.')
    if i==0 and ((model=='gpt-5.5' and effort in ('max','ultra')) or ('luna' in model and effort=='ultra')):
        raise ValueError('This model does not offer that effort.')
    if i==3 and model and model not in MODELS[i]:
        raise ValueError('Choose a model supported by this Desktop version.')
    return dict(model=model,effort=effort)

def setup(db):
    db.execute('create table if not exists asterhall_choices(agent integer primary key, model text not null, effort text not null)')

def read(db):
    options=[default(i) for i in profiles.SLOTS]
    for i,model,effort in db.execute('select agent,model,effort from asterhall_choices'):
        options[i]=validate(i,dict(model=model,effort=effort))
    return options

def save(db,i,choice):
    value=validate(i,choice)
    db.execute('insert or replace into asterhall_choices values(?,?,?)',(i,value['model'],value['effort']))
    return value

def memory_plugin():
    home=Path(os.environ.get('DSH_HOME') or Path.home()/'.dsh')
    profiles=home/'profiles'
    plugin=profiles/'desktop/node_modules/dsh-plugin-memory/lib/index.js'
    if not plugin.is_file():return None
    try:
        desktop=json.loads((profiles/'desktop/package.json').read_text(encoding='utf8'))
        active=profiles/'acp/package.json'
        transport=json.loads(active.read_text(encoding='utf8')) if active.exists() else {}
        if 'dsh-plugin-memory' in transport.get('dependencies',{}):return 'native'
        # Preserve an existing ACP patch and any explicit per-profile opt-out.
        for profile in ['acp','desktop']:
            patch=profiles/profile/'cordis.patch.yml'
            if patch.exists() and re.search(r'(?m)^\s*-?\s*id:\s*[\x22\x27]?dsh-memory\b',patch.read_text(encoding='utf8')):
                return 'native' if profile=='acp' else None
        if 'dsh-plugin-memory' in desktop.get('dependencies',{}):return plugin.as_uri()
    except (OSError,ValueError):return None
    return None

def integrations():
    value=memory_plugin()
    return ['Native CLI profile'] * 3 + [
        'Native memory profile' if value=='native' else 'Desktop memory bridge' if value else 'Native ACP profile']

@contextmanager
def arguments(i,settings):
    choice=validate(i,settings)
    i=profiles.provider(i)
    model,effort=choice['model'],choice['effort']
    if i!=3:
        flags=['--model',model] if model else []
        if effort:
            flags+=['-c','model_reasoning_effort="'+effort+'"'] if i==0 else ['--effort',effort]
        yield flags
        return
    # The packaged headless preset disables the signed-in account service.
    # Use the native ACP preset with the same account route as Desktop.
    config=dict(provider='deepseek-account',model=model or 'deepseek-flash')
    patches=[dict(id='acp',config=config),dict(id='agent-default-model',config=config)]
    memory=memory_plugin()
    if memory and memory!='native':
        patches.append(dict(insert=[dict(id='dsh-memory',name=memory)]))
    with TemporaryDirectory(prefix='asterhall-choice-') as tmp:
        path=Path(tmp)/'selection.yml'
        path.write_text(json.dumps(patches),encoding='utf8')
        yield ['--patch',str(path)]
