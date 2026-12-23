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

class Chapters(Local):
    """Writes the script one chapter at a time; the long sources come first, so the server reads them only once."""
    def generate(self,label,prompt,**k):
        if label!='write': return super().generate(label,prompt,**k)
        head=prompt.split('Return ONE JSON object only')[0]
        sc=schema.script_schema()['properties']; S={'type':'string'}
        def obj(p): return {'type':'object','properties':p,'required':list(p),'additionalProperties':False}
        plan=super().generate('plan',head+"""FIRST STEP: PLAN ONLY. Return JSON: title (max 70 characters), description_hook, tags (8-14), thumbnail_text
(lines: 3 lines of at most 18 characters, ALL CAPS; number: at most 24 characters), and chapters: exactly 8, each with a
title (2-4 words) and points (5-7 specific facts from the source text, with their names, dates and numbers). Every fact
belongs to ONE chapter only. Chapter 1 is the cold open, chapter 8 answers the video's question.""",want_json=True,temperature=.6,
            schema=obj({'title':S,'description_hook':S,'tags':sc['tags'],'thumbnail_text':sc['thumbnail_text'],
                        'chapters':{'type':'array','minItems':8,'maxItems':8,'items':obj({'title':S,'points':{'type':'array','items':S}})}}))
        chapters,said=[],[]
        n=len(plan['chapters'])
        for i,c in enumerate(plan['chapters'],1):
            lo,hi=(3,5) if i==1 else (6,8)
            words='60-90' if i==1 else '130-160'
            ask=head+f"""THE PLAN
{json.dumps(plan['chapters'],ensure_ascii=False)}

ALREADY SAID IN EARLIER CHAPTERS (never repeat a fact or a sentence)
{chr(10).join(said) or '(nothing yet)'}

NOW WRITE ONLY CHAPTER {i} OF {n}: "{c['title']}". {lo}-{hi} beats, {words} words of narration in this chapter; each beat 18-28 words.
Give {1 if i==1 else 2}-3 of its beats a photo of a named real thing, never two photos in a row. Do not sum up, and do not announce what comes next."""
            if i==n: ask+=' The last two beats are a "recap" mg beat and then an "end_card" mg beat, both with narration.'
            ask+='\nReturn JSON: {"title": "...", "beats": [{"say": "...", "visual": {...}}]}'
            item=dict(sc['chapters']['items']); item['properties']=dict(item['properties'])
            item['properties']['beats']=dict(item['properties']['beats'],minItems=lo,maxItems=hi+(2 if i==n else 0))
            ch=super().generate(f'chapter{i}',ask,want_json=True,temperature=.7,schema=item)
            print('  words',sum(len(b['say'].split()) for b in ch['beats']),flush=True)
            said+=[b['say'] for b in ch['beats']]; chapters.append(ch)
        return {**{k:plan[k] for k in ('title','description_hook','tags','thumbnail_text')},'chapters':chapters}
t=time.time();b=Chapters()
edl=write.write('2026-12-24',b)
p=write.save(edl,'2026-12-24',HERE)
open(os.path.join(HERE,'script.txt'),'w').write(edl['title']+'\n\n'+'\n\n'.join('## '+c['title']+'\n'+'\n'.join(x['say'] for x in c['beats']) for c in edl['chapters']))
print('DONE',schema.words(edl),'words',len(edl['chapters']),'chapters',round((time.time()-t)/60,1),'min',p,b.log,flush=True)
