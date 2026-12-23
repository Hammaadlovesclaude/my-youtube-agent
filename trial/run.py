import sys,time,json,os
sys.path.insert(0,os.getcwd())
import base64
HERE='trial-out'
os.makedirs(HERE,exist_ok=True)
import requests
from agent import llm
from agent.explainer import write,schema
U='http://127.0.0.1:8737/v1/chat/completions'
class Local:
    log=[];spent=0;left=99;cap=99
    def preflight(self):pass
    def summary(self):return str(self.log)
    def generate(self,label,prompt,system='',want_json=False,temperature=.7,timeout=0,images=None,schema=None,**k):
        if images and os.getenv('VISION')!='1': raise llm.LLMError('no vision')
        c=prompt if not images else [{'type':'text','text':prompt}]+[{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(i).decode()}} for i in images]
        for n in range(2):
            t=time.time();b={'messages':[{'role':'user','content':c}],'temperature':temperature,'max_tokens':14000}
            if schema and n==0:b['response_format']={'type':'json_schema','json_schema':{'name':'x','schema':schema}}
            elif want_json:b['response_format']={'type':'json_object'}
            r=requests.post(U,json=b,timeout=9000)
            if r.status_code!=200: print('HTTP',r.status_code,r.text[:300],flush=True);continue
            j=r.json();x=j['choices'][0]['message']['content'];self.log.append((label,round(time.time()-t)))
            print('[local]',label,round(time.time()-t),'s',j['usage'],j['choices'][0]['finish_reason'],flush=True)
            open(os.path.join(HERE,f'reply-{len(self.log)}-{label}.txt'),'w').write(x)
            try:return llm.parse_json(x) if want_json else x
            except ValueError as e:print('bad json',e,flush=True)
        raise llm.LLMError('local failed '+label)
t=time.time();b=Local()
edl=write.write('2026-12-24',b)
p=write.save(edl,'2026-12-24',HERE)
print('DONE',schema.words(edl),'words',len(edl['chapters']),'chapters',round((time.time()-t)/60,1),'min',p,b.log,flush=True)
