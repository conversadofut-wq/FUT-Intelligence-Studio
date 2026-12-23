"""FUT Intelligence Studio - analysis and media helpers (local-first)."""
import csv
import io
import json
import math
import os
import re
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DB_PATH = Path(__file__).resolve().parent / 'data' / 'studio.sqlite3'
FIELDS = ['platform','title','published_at','views','reach','avg_watch_sec','duration_sec','completion_pct','followers_gained','hook','format','url']


def database(path=DB_PATH):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute('''CREATE TABLE IF NOT EXISTS videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT NOT NULL, title TEXT NOT NULL,
        published_at TEXT, views INTEGER NOT NULL DEFAULT 0, reach INTEGER,
        avg_watch_sec REAL, duration_sec REAL, completion_pct REAL, followers_gained INTEGER,
        hook TEXT, format TEXT, url TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
    con.commit()
    return con


def clean_number(x, integer=False):
    if x is None or str(x).strip() == '': return None
    val = float(str(x).strip().replace(',','.'))
    if not math.isfinite(val): raise ValueError('Número não finito')
    if val < 0: raise ValueError('Métricas não podem ser negativas')
    return int(val) if integer else val


def normalize(row):
    platform = str(row.get('platform','')).strip()
    if platform not in ('YouTube Shorts','Instagram Reels','TikTok'):
        raise ValueError('Plataforma inválida')
    title = str(row.get('title','')).strip()
    if not title: raise ValueError('Título obrigatório')
    date = str(row.get('published_at','')).strip()
    if date: datetime.strptime(date,'%Y-%m-%d')
    result = {k: (str(row.get(k) or '').strip() if k in ('platform','title','published_at','hook','format','url') else clean_number(row.get(k), k in ('views','reach','followers_gained'))) for k in FIELDS}
    result['views'] = result['views'] or 0
    if result['completion_pct'] is not None and result['completion_pct'] > 100:
        raise ValueError('Conclusão deve ser entre 0 e 100')
    return result


def save_video(con, row):
    d = normalize(row)
    con.execute(f"INSERT INTO videos ({','.join(FIELDS)}) VALUES ({','.join('?' for _ in FIELDS)})", [d[k] for k in FIELDS])
    con.commit()


def import_csv(con, raw):
    contents = raw.decode('utf-8-sig') if isinstance(raw,bytes) else raw
    reader = csv.DictReader(io.StringIO(contents))
    if not reader.fieldnames or any(k not in reader.fieldnames for k in ('platform','title','views')):
        raise ValueError('CSV precisa ter as colunas platform, title e views')
    valid=[]; errors=[]
    for idx,row in enumerate(reader,2):
        try: valid.append(normalize(row))
        except Exception as exc: errors.append(f'Linha {idx}: {exc}')
    with con:
        for d in valid:
            con.execute(f"INSERT INTO videos ({','.join(FIELDS)}) VALUES ({','.join('?' for _ in FIELDS)})", [d[k] for k in FIELDS])
    return len(valid),errors


def get_videos(con):
    return [dict(r) for r in con.execute('SELECT * FROM videos ORDER BY id DESC').fetchall()]


def group_stats(rows):
    result=[]
    groups={}
    for r in rows:
        key=(r['platform'],r.get('format') or 'Não informado')
        groups.setdefault(key,[]).append(r)
    for (platform,fmt),items in groups.items():
        values=[int(i['views']) for i in items]
        result.append({'Plataforma':platform,'Formato':fmt,'Vídeos':len(items),'Mediana de views':median(values),'Total de views':sum(values)})
    return result


def video_diagnostics(row, peers):
    findings=[]
    v=float(row.get('views') or 0)
    comparison=[float(r.get('views') or 0) for r in peers if r.get('platform')==row.get('platform') and r.get('id')!=row.get('id')]
    if len(comparison)>=3:
        base=median(comparison)
        if base>0: findings.append(f'Visualizações: {v/base:.1f}x a mediana de {len(comparison)} outros vídeos da mesma plataforma (sem controle por idade do post).')
    else: findings.append('Faltam ao menos 3 outros vídeos da mesma plataforma para comparação interna.')
    duration=row.get('duration_sec'); avg=row.get('avg_watch_sec')
    if duration and avg is not None:
        findings.append(f'Tempo médio assistido / duração: {avg/duration*100:.1f}% (não equivale à taxa de conclusão).')
        if avg/duration < .4: findings.append('Hipótese para testar: antecipar o fato principal e remover contexto inicial excessivo.')
    else: findings.append('Sem duração e tempo médio: não é possível avaliar a permanência relativa.')
    if row.get('completion_pct') is not None:
        findings.append(f'Taxa de conclusão informada: {row["completion_pct"]:.1f}% (verifique definição usada pela plataforma).')
    findings.append('Causa de queda não comprovada: compare uma curva de retenção real e cenas do vídeo antes de concluir.')
    return findings


def hook_review(text):
    s=' '.join(text.split()); words=s.split(); results=[]
    if not s: return ['Cole um roteiro para analisar.']
    first=' '.join(words[:18])
    results.append(f'Abertura (~18 palavras): “{first}”')
    if len(words)>35 and not re.search(r'[?!]',first): results.append('Experimento: testar uma pergunta ou afirmação específica nos primeiros segundos.')
    if re.search(r'^(fala|salve|olá|oi|e aí|bom dia)',s,re.I): results.append('Possível demora: a saudação aparece antes do acontecimento central.')
    if len(words)>95: results.append(f'O roteiro possui {len(words)} palavras; a ~160 palavras/min isso representa ~{len(words)/160*60:.0f}s, antes de pausas.')
    else: results.append(f'{len(words)} palavras; duração aproximada a 160 palavras/min: {len(words)/160*60:.0f}s (estimativa).')
    if not '?' in s: results.append('Considere testar um fechamento que convide a uma opinião específica, sem alongar o vídeo.')
    results.append('Essas verificações são heurísticas, não previsões de visualizações.')
    return results


def api_get(endpoint,params,key):
    p=dict(params); p['key']=key
    url='https://www.googleapis.com/youtube/v3/'+endpoint+'?'+urlencode(p)
    req=Request(url,headers={'User-Agent':'FUTIntelligenceStudio/0.1'})
    try:
        with urlopen(req,timeout=18) as r: return json.load(r)
    except Exception as e:
        # Avoid exposing URLs, which contain the API key
        raise RuntimeError('Falha na API YouTube: verifique a chave, cotas, conectividade e habilitação da API.') from None


def youtube_radar(key,query,limit=20,days=14):
    from datetime import timedelta
    since=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat(timespec='seconds').replace('+00:00','Z')
    result=api_get('search',{'part':'snippet','q':query,'type':'video','order':'date','publishedAfter':since,'maxResults':min(limit,50)},key)
    ids=[x['id']['videoId'] for x in result.get('items',[]) if x.get('id',{}).get('videoId')]
    if not ids:return []
    stats=api_get('videos',{'part':'statistics,contentDetails,snippet','id':','.join(ids)},key)
    now=datetime.now(timezone.utc)
    records=[]
    for item in stats.get('items',[]):
        v=int(item.get('statistics',{}).get('viewCount',0))
        ts=item['snippet']['publishedAt']; date=datetime.fromisoformat(ts.replace('Z','+00:00'))
        hours=max((now-date).total_seconds()/3600,1)
        records.append({'Título':item['snippet']['title'],'Canal':item['snippet']['channelTitle'],
          'Views':v,'Idade (dias)':round(hours/24,1),'Views/dia':round(v*24/hours),
          'Link':'https://www.youtube.com/watch?v='+item['id'], 'Publicado':ts[:10]})
    # cohort score, not true channel performance
    base=median([r['Views/dia'] for r in records]) if records else 0
    for r in records: r['Índice da busca']=round(r['Views/dia']/base,2) if base>0 else None
    return sorted(records,key=lambda a:a['Views/dia'],reverse=True)


def command_available(binary):
    from shutil import which
    return which(binary) is not None


def probe(path):
    p=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type','-of','json',str(path)],capture_output=True,text=True,timeout=30)
    if p.returncode: raise RuntimeError('FFprobe não conseguiu ler o vídeo.')
    data=json.loads(p.stdout); return float(data['format']['duration']),any(x.get('codec_type')=='audio' for x in data.get('streams',[]))


def parse_silences(stderr, duration, pad=.12, min_clip=.20):
    starts=[float(x) for x in re.findall(r'silence_start:\s*([0-9.]+)',stderr)]
    ends=[float(x) for x in re.findall(r'silence_end:\s*([0-9.]+)',stderr)]
    events=[]
    for s in starts:
        e=next((x for x in ends if x>=s),duration)
        events.append((s,e))
    events.sort(); clips=[]; pos=0.0
    for s,e in events:
        a=max(pos,0); b=min(duration,s+pad)
        if b-a>=min_clip: clips.append((a,b))
        pos=max(pos,e-pad)
    if duration-pos>=min_clip: clips.append((pos,duration))
    return clips


def silence_edit(source,dest,noise=-35,min_silence=.45,pad=.12):
    if not(command_available('ffmpeg') and command_available('ffprobe')):
        raise RuntimeError('Instale o FFmpeg e inclua ffmpeg/ffprobe no PATH.')
    duration,audio=probe(source)
    if not audio: raise RuntimeError('O vídeo não possui faixa de áudio para detectar pausas.')
    detected=subprocess.run(['ffmpeg','-hide_banner','-i',str(source),'-af',f'silencedetect=noise={int(noise)}dB:d={min_silence}','-f','null','-'],capture_output=True,text=True,timeout=3600)
    clips=parse_silences(detected.stderr,duration,pad)
    if not clips: raise RuntimeError('Nenhum trecho útil detectado. Ajuste o limiar de silêncio.')
    if len(clips)>120: raise RuntimeError('Mais de 120 cortes: aumente a duração mínima de silêncio.')
    if len(clips)==1 and clips[0][0] == 0 and abs(clips[0][1]-duration)<.05:
        raise RuntimeError('Nenhuma pausa longa detectada. O vídeo original já está sem silêncios dentro do limite escolhido.')
    chain=[]
    for i,(a,b) in enumerate(clips):
        chain.append(f'[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]')
        chain.append(f'[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]')
    refs=''.join(f'[v{i}][a{i}]' for i in range(len(clips)))
    chain.append(f'{refs}concat=n={len(clips)}:v=1:a=1[outv][outa]')
    cmd=['ffmpeg','-y','-hide_banner','-loglevel','error','-i',str(source),'-filter_complex',';'.join(chain),'-map','[outv]','-map','[outa]','-c:v','libx264','-preset','veryfast','-crf','21','-c:a','aac','-b:a','160k','-movflags','+faststart',str(dest)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=3600)
    if p.returncode: raise RuntimeError('Erro ao exportar vídeo com FFmpeg: '+p.stderr[-500:])
    return {'clips':len(clips),'original_sec':round(duration,2),'edited_sec':round(sum(b-a for a,b in clips),2),'output':str(dest)}


def srt_timestamp(t):
    ms=round(t*1000)
    return f'{ms//3600000:02d}:{(ms//60000)%60:02d}:{(ms//1000)%60:02d},{ms%1000:03d}'


def transcribe_to_srt(source,model='base',device='cpu'):
    try: from faster_whisper import WhisperModel
    except ImportError: raise RuntimeError('Instale o complemento: pip install faster-whisper') from None
    wm=WhisperModel(model,device=device,compute_type='int8' if device=='cpu' else 'float16')
    segments,_=wm.transcribe(str(source),language='pt',vad_filter=True)
    blocks=[]
    for i,seg in enumerate(segments,1):
        blocks.append(f'{i}\n{srt_timestamp(seg.start)} --> {srt_timestamp(seg.end)}\n{seg.text.strip()}')
    return '\n\n'.join(blocks)+'\n' if blocks else ''


def ask_ollama(prompt,model='llama3.2:3b'):
    req=Request('http://127.0.0.1:11434/api/generate',data=json.dumps({'model':model,'prompt':prompt,'stream':False}).encode(),headers={'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=180) as resp: return json.load(resp).get('response','')
    except Exception: raise RuntimeError('Ollama local indisponível. Execute ollama serve e baixe o modelo escolhido.') from None
