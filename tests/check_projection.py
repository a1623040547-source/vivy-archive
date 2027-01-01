"""Check a local synthetic Chat Completions capture, including historical tool outputs."""
import hashlib
import json
from pathlib import Path
import sys


def verify(folder, start, build, expected):
    for n, want in enumerate(expected):
        for phase in range(3):
            file=folder/(str(start+3*n+phase)+'.json')
            messages=json.loads(file.read_bytes())['messages']
            history=[json.loads(m['content']) for m in messages[:-1] if m['role']=='tool']
            if any('presentation' in m.get('data',{}) for m in history if isinstance(m,dict)):
                raise ValueError(f'{file.name}: old preference replayed')
            body=messages[-1]['content']
            if phase==0:
                if messages[-1]['role']!='user':
                    raise ValueError('Missing user turn')
                continue
            data=json.loads(body)
            if phase==1:
                if data['build']!=build or data['catalog']!='vivy_core':
                    raise ValueError('Wrong build or source')
                continue
            call,=messages[-2]['tool_calls']
            name=call['function']
            expected_call=dict(namespace='archive',action='lookup',args=dict(query='@practice/cookbook/1.0.1/experiment'))
            if (messages[-1]['role']!='tool' or messages[-1]['tool_call_id']!=call['id'] or
                    name['name']!='skill_call' or json.loads(name['arguments'])!=expected_call):
                raise ValueError('Wrong tool or chapter request')
            if data['namespace']!='archive' or data['action']!='lookup':
                raise ValueError('Wrong receipt')
            if want=='declined':
                if data.get('code')!='declined' or data['ok'] or 'data' in data:
                    raise ValueError('Preference returned after refusal')
            else:
                ref=data['data']
                if (ref.get('book'),ref.get('version'),ref.get('sha256'))!=(
                        'cookbook','1.0.1','f6ae02b6907dbb2669f2943604dd348599a2b9a8ac91a3b7aef1085d90f6fd29'):
                    raise ValueError('Wrong method or edition')
                if ref['status']!='found' or ref.get('presentation')!=want:
                    raise ValueError(f'{file.name}: missing or incorrect reference')
                if hashlib.sha256(ref['payload'].encode()).hexdigest()!=ref['sha256']:
                    raise ValueError('Changed chapter text')
                if set(ref)!={'status','strategy','payload','sha256','book','version','presentation'}:
                    raise ValueError('Unexpected evidence')
    return len(expected)


if __name__=='__main__':
    folder,start,build=sys.argv[1:]
    print(verify(Path(folder),int(start),int(build),[
        dict(role='matsumoto',purpose='reading',revision=2,format='prose'),
        dict(role='ophelia',purpose='reading',revision=1,format='list'),
        'declined']))
