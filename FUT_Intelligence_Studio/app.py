from pathlib import Path
from datetime import date
import csv
import io
import os
import tempfile
import streamlit as st
import pandas as pd
from core import (database,save_video,get_videos,import_csv,group_stats,video_diagnostics,hook_review,
                  youtube_radar,command_available,silence_edit,transcribe_to_srt,ask_ollama,FIELDS)

st.set_page_config(page_title='FUT Intelligence Studio',page_icon='⚽',layout='wide')
st.markdown('''<style>.block-container{padding-top:1.5rem}.stMetric{border:1px solid #334155;border-radius:12px;padding:12px}</style>''',unsafe_allow_html=True)
st.title('⚽ FUT Intelligence Studio')
st.caption('Protótipo local • Dados reais apenas • Sem assinatura ou créditos pagos')
con=database()
page=st.sidebar.radio('Módulos',['📊 Analytics','📡 Radar YouTube','🎬 Editor local','🧠 Hook Doctor','⚙️ Guia e configurações'])
st.sidebar.info('Funciona no seu computador. API YouTube, Whisper e Ollama são opcionais.')

if page=='📊 Analytics':
    st.header('Desempenho dos seus vídeos')
    with st.expander('➕ Cadastrar vídeo manualmente'):
        with st.form('newvideo'):
            a,b=st.columns(2)
            with a:
                platform=st.selectbox('Plataforma',['YouTube Shorts','Instagram Reels','TikTok'])
                title=st.text_input('Título / tema')
                published=st.date_input('Data de publicação',value=date.today())
                views=st.number_input('Visualizações',min_value=0,step=1)
                reach=st.number_input('Alcance (0 = não informado)',min_value=0,step=1)
                followers=st.number_input('Seguidores ganhos (0 = não informado)',min_value=0,step=1)
            with b:
                avg=st.number_input('Tempo médio assistido em segundos (0 = não informado)',min_value=0.,step=.1)
                duration=st.number_input('Duração em segundos (0 = não informado)',min_value=0.,step=.1)
                completion=st.number_input('Taxa de conclusão % (0 = não informado)',min_value=0.,max_value=100.,step=.1)
                fmt=st.selectbox('Formato',['React','Produzido','Outro'])
                hook=st.text_input('Gancho utilizado')
                url=st.text_input('URL do vídeo (opcional)')
            submit=st.form_submit_button('Salvar vídeo')
            if submit:
                try:
                    save_video(con,{'platform':platform,'title':title,'published_at':str(published),'views':views,'reach':reach or None,
                        'avg_watch_sec':avg or None,'duration_sec':duration or None,'completion_pct':completion or None,
                        'followers_gained':followers or None,'hook':hook,'format':fmt,'url':url})
                    st.success('Vídeo salvo.');st.rerun()
                except Exception as e:st.error(str(e))
    with st.expander('📥 Importar CSV e baixar modelo'):
        sample='platform,title,published_at,views,reach,avg_watch_sec,duration_sec,completion_pct,followers_gained,hook,format,url\nYouTube Shorts,EXEMPLO - substitua pelos seus dados,2026-11-01,1200,,12,30,15,2,Um jogador surpreendeu,React,\n'
        st.download_button('Baixar modelo CSV (contém EXEMPLO)',sample.encode('utf-8'),'modelo_importacao.csv','text/csv')
        uploaded=st.file_uploader('Selecione CSV real',type=['csv'])
        if uploaded and st.button('Importar linhas válidas'):
            try:
                n,errors=import_csv(con,uploaded.getvalue());st.success(f'{n} linhas importadas.')
                if errors:st.warning('\n'.join(errors[:30]))
            except Exception as e:st.error(str(e))
    videos=get_videos(con)
    if not videos:
        st.info('Nenhum vídeo salvo ainda. Cadastre o primeiro ou importe um CSV. O modelo de exemplo NÃO é importado automaticamente.')
    else:
        df=pd.DataFrame(videos)
        platforms=st.multiselect('Filtrar plataformas',sorted(df.platform.unique()),default=sorted(df.platform.unique()))
        fdf=df[df.platform.isin(platforms)]
        if not fdf.empty:
            c1,c2,c3=st.columns(3)
            c1.metric('Vídeos',len(fdf));c2.metric('Views totais',f'{int(fdf.views.sum()):,}'.replace(',','.'))
            c3.metric('Mediana de views',f'{float(fdf.views.median()):,.0f}'.replace(',','.'))
            st.subheader('Visualizações por vídeo')
            st.bar_chart(fdf.set_index('title')['views'])
            st.subheader('Comparação por plataforma e formato')
            st.dataframe(pd.DataFrame(group_stats(fdf.to_dict('records'))),use_container_width=True,hide_index=True)
            st.subheader('Seus registros')
            st.dataframe(fdf[['platform','title','published_at','views','reach','avg_watch_sec','duration_sec','completion_pct','followers_gained','hook','format']],use_container_width=True,hide_index=True)
            chosen=st.selectbox('Diagnosticar vídeo',fdf['id'].tolist(),format_func=lambda x: fdf.loc[fdf.id==x,'title'].iloc[0])
            row=next(r for r in videos if r['id']==chosen)
            for finding in video_diagnostics(row,videos):st.write('• '+finding)
            st.download_button('Exportar registros CSV',df[FIELDS].to_csv(index=False).encode('utf-8-sig'),'videos_fut.csv','text/csv')
            if st.button('Excluir este registro',type='secondary'):
                con.execute('DELETE FROM videos WHERE id=?',(chosen,));con.commit();st.rerun()

elif page=='📡 Radar YouTube':
    st.header('Radar de tendências no YouTube')
    st.info('Índice da busca = views/dia dividido pela mediana dos resultados retornados. Não é a média histórica do canal e não prevê viralização. Vídeos recentes podem ter grandes oscilações.')
    key=st.text_input('Chave YouTube Data API v3 (não é salva)',type='password',value=os.environ.get('YOUTUBE_API_KEY',''))
    query=st.text_input('Pesquisa de futebol',value='futebol internacional')
    days=st.slider('Publicados nos últimos (dias)',1,30,7)
    n=st.slider('Resultados',5,50,20,step=5)
    if st.button('Pesquisar vídeos públicos'):
        if not key:st.warning('Adicione sua chave gratuita do Google Cloud. Veja a aba Guia.')
        else:
            try:
                with st.spinner('Consultando API oficial...'):rows=youtube_radar(key,query,n,days)
                st.session_state['radar']=rows
            except Exception as e:st.error(str(e))
    if 'radar' in st.session_state:
        rows=st.session_state['radar']
        if rows:
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True,column_config={'Link':st.column_config.LinkColumn('Link do vídeo')})
            st.download_button('Exportar radar CSV',pd.DataFrame(rows).to_csv(index=False).encode('utf-8-sig'),'radar_youtube.csv','text/csv')
        else:st.warning('Nenhum resultado encontrado nessa janela.')
    st.caption('A API oficial possui cotas gratuitas, não créditos pagos. Os resultados não são necessariamente Shorts: valide a duração e o formato antes de usar como referência.')

elif page=='🎬 Editor local':
    st.header('Editor automático local')
    st.write('Primeira versão: identifica silêncio e exporta uma cópia com pausas removidas. Também oferece legendas SRT com transcrição local opcional.')
    st.warning('Sempre revise os cortes. Música de fundo, ruído e fala baixa podem prejudicar a detecção.')
    st.write('FFmpeg:', '✅ encontrado' if command_available('ffmpeg') and command_available('ffprobe') else '❌ não encontrado — siga o guia')
    mode=st.radio('Origem do vídeo',['Caminho do arquivo no PC','Enviar vídeo (até o limite de upload)'],horizontal=True)
    source=None
    if mode=='Caminho do arquivo no PC':
        path=st.text_input('Caminho completo, ex.: C:\\Videos\\meu_video.mp4')
        if path:source=Path(path.strip().strip('"'))
    else:
        uploaded=st.file_uploader('Selecione MP4, MOV ou MKV',type=['mp4','mov','mkv'])
        if uploaded:
            tmp=Path(tempfile.gettempdir())/'fut_studio_upload';tmp.mkdir(exist_ok=True)
            import uuid
            if st.session_state.get('upload_name')!=uploaded.name or 'upload_path' not in st.session_state:
                target=tmp/(uuid.uuid4().hex+Path(uploaded.name).suffix.lower())
                with open(target,'wb') as f:f.write(uploaded.getbuffer())
                st.session_state['upload_path']=str(target);st.session_state['upload_name']=uploaded.name
            source=Path(st.session_state['upload_path'])
    a,b=st.columns(2)
    noise=a.slider('Sensibilidade do silêncio (dB)',-55,-20,-35)
    min_silence=b.slider('Duração mínima de pausa (s)',.2,1.5,.45,.05)
    pad=st.slider('Margem preservada em cada corte (s)',0.,.4,.12,.02)
    if st.button('✂️ Remover pausas e gerar MP4'):
        if not source or not source.is_file():st.error('Selecione um arquivo válido que exista no computador onde o app está rodando.')
        else:
            dest=source.with_name(source.stem+'_SEM_PAUSAS.mp4')
            try:
                with st.spinner('Renderizando em seu computador...'):result=silence_edit(source,dest,noise,min_silence,pad)
                st.success(f"Exportado: {dest} • {result['original_sec']}s → {result['edited_sec']}s • {result['clips']} trechos")
                if dest.stat().st_size < 200_000_000:
                    with open(dest,'rb') as f:st.download_button('Baixar MP4',f.read(),dest.name,'video/mp4')
            except Exception as e:st.error(str(e))
    st.divider();st.subheader('Legendas automáticas via Whisper (opcional)')
    model=st.selectbox('Modelo',['tiny','base','small'],index=1)
    device=st.radio('Processamento',['cpu','cuda'],horizontal=True,help='CUDA só funciona com bibliotecas NVIDIA compatíveis. CPU é a opção mais segura.')
    if st.button('📝 Transcrever e criar SRT'):
        if not source or not source.is_file():st.error('Selecione um arquivo válido.')
        else:
            try:
                with st.spinner('Transcrevendo localmente...'):srt=transcribe_to_srt(source,model,device)
                st.download_button('Baixar legenda .srt',srt,source.stem+'.srt','text/plain')
                st.text_area('Prévia das legendas',srt,height=220)
            except Exception as e:st.error(str(e))

elif page=='🧠 Hook Doctor':
    st.header('Diagnóstico de roteiro e abertura')
    script=st.text_area('Cole o roteiro do vídeo',height=190,placeholder='Esse jogador...')
    if script:
        for finding in hook_review(script):st.write('• '+finding)
    st.divider()
    st.subheader('Análise opcional por IA local (Ollama)')
    st.caption('Não exige chave nem créditos, mas é preciso instalar o Ollama e baixar um modelo. Não há garantia de precisão ou previsão de views.')
    model=st.text_input('Modelo local',value='llama3.2:3b')
    if st.button('Analisar com IA local'):
        if not script.strip():st.warning('Cole o roteiro primeiro.')
        else:
            try:
                prompt=('Você é editor jornalístico de vídeos curtos de futebol. Analise este roteiro sem inventar fatos nem prometer viralização. '
                        'Responda em português brasileiro com: força do gancho 0-3s, pontos de lentidão, checagens factuais necessárias, '
                        'uma alternativa de abertura e um teste A/B. Seja específico. ROTEIRO:\n'+script)
                with st.spinner('Consultando o modelo local...'):st.write(ask_ollama(prompt,model))
            except Exception as e:st.error(str(e))

else:
    st.header('Guia rápido')
    st.markdown('''**Comece assim:**\n1. Execute `INSTALAR_WINDOWS.bat` (Python 3.11/3.12 necessário).\n2. Execute `INICIAR_WINDOWS.bat` para abrir o painel local.\n3. Analytics: cadastre 5–10 vídeos reais ou importe CSV.\n4. Editor: instale FFmpeg pelo gerenciador de pacotes ou site oficial; teste com cópia de vídeo curto.\n5. Radar: ative **YouTube Data API v3** no Google Cloud e crie uma chave de API. A chave é digitada na interface e não gravada no banco de dados.\n6. IA opcional: `pip install faster-whisper` na pasta virtual para legendas; Ollama com `ollama pull llama3.2:3b` para análise de roteiros.\n\n**Privacidade:** este app não cria login e foi projetado para rodar apenas no endereço local `127.0.0.1`. Não o exponha à internet. O radar acessa a API do Google quando você pesquisa, e o Ollama faz inferência local após baixar o modelo.\n\n**Limitações:** não acessa métricas privadas de redes sociais automaticamente, não gera uma porcentagem comprovada de viralização e não cria edições complexas cinematográficas por comandos de texto. Ele fornece uma base verificável para evoluir.''')
