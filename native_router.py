"""Fixed-upstream native router UI bridge; never forwards browser authentication."""
import re,posixpath
from urllib.parse import urlsplit,urljoin,unquote
from flask import request,Response,jsonify
PREFIX='/router-native/'
UNLOCK="<script>Object.defineProperty(window,'menuType',{value:''});Object.defineProperty(window,'display_mask',{value:'FFF FFF FFF FFF FFF FFF FFF FFF FFF'});</script>"

def rewrite(text,base):
 text=re.sub(r'(?:\.\./)+(html|cgi-bin)/',lambda m:PREFIX+m.group(1)+'/',text)
 text=text.replace(base,PREFIX.rstrip('/'))
 for root in ('/cgi-bin/','/html/'):
  text=text.replace(root,PREFIX.rstrip('/')+root)
 # Undo the doubled prefix caused by absolute upstream URLs.
 text=text.replace(PREFIX.rstrip('/')+PREFIX,PREFIX)
 return text

def install(app,backend):
 @app.route('/router-native/<path:path>',methods=['GET','POST'])
 def native(path):
  decoded=unquote(path)
  if '\\' in decoded or '\x00' in decoded or '..' in decoded.split('/') or not decoded.startswith(('cgi-bin/','html/')):return 'Ruta no permitida',400
  if request.content_length and request.content_length>32*1024*1024:return 'Archivo demasiado grande',413
  try:
   with backend.lock:
    if backend.session is None:return Response('Conecta al router desde el panel antes de abrir la interfaz avanzada.',status=401,content_type='text/plain; charset=utf-8')
    base,_=backend.settings();query=request.query_string.decode('ascii')
    query=query.replace('/router-native/html/','../html/').replace('%2Frouter-native%2Fhtml%2F','../html/')
    url=base+'/'+path+('?' + query if query else '')
    headers={'Referer':base+'/cgi-bin/indexmain.cgi'}
    if request.headers.get('Content-Type'):headers['Content-Type']=request.headers['Content-Type']
    upstream=backend.session.request(request.method,url,headers=headers,data=request.get_data() if request.method=='POST' else None,timeout=35,allow_redirects=False)
    content_type=upstream.headers.get('Content-Type','application/octet-stream')
    location=upstream.headers.get('Location')
    if location:
     target=urlsplit(urljoin(url,location))
     if target.scheme!='https' or target.netloc!=urlsplit(base).netloc:return 'RedirecciÃƒÆ’Ã‚Â³n externa bloqueada',502
     local=PREFIX+target.path.lstrip('/')+('?' + target.query if target.query else '')
     return Response('',status=upstream.status_code,headers={'Location':local})
    data=upstream.content
    textual=any(x in content_type.lower() for x in ('html','javascript','json','css','xml','text/')) or path.endswith(('.js','.json','.css','.html','.htm'))
    if textual:
     # Honor declared encoding; legacy pages without a charset use UTF-8 on this router.
     m=re.search(r'charset\s*=\s*([\w-]+)',content_type,re.I);encoding=m.group(1) if m else 'utf-8'
     try:text=data.decode(encoding)
     except (UnicodeDecodeError,LookupError):text=data.decode('latin-1')
     text=rewrite(text,base)
     if path=='cgi-bin/indexmain.cgi':
      if re.search('<head[^>]*>',text,re.I):text=re.sub(r'(<head[^>]*>)',lambda m:m.group(1)+UNLOCK,text,count=1,flags=re.I)
      else:text=UNLOCK+text
     data=text.encode('utf-8');content_type=content_type.split(';')[0]+'; charset=utf-8'
     if path.endswith('.js'):content_type='application/javascript; charset=utf-8'
     if path.endswith('.json'):content_type='application/json; charset=utf-8'
     if path.endswith('.css'):content_type='text/css; charset=utf-8'
    result=Response(data,status=upstream.status_code,content_type=content_type)
    if upstream.headers.get('Content-Disposition'):result.headers['Content-Disposition']=upstream.headers['Content-Disposition']
    return result
  except Exception as exc:
   app.logger.warning('Native bridge error: %s',type(exc).__name__)
   return Response('No se pudo cargar la interfaz original. Reconecta desde el panel y vuelve a abrirla. No reintentes guardar sin comprobar el estado del router.',status=502,content_type='text/plain; charset=utf-8')
