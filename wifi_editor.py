"""Wi-Fi form adapters. Credentials remain server-side; no router writes on GET."""
import hashlib,hmac,json,re,secrets
from urllib.parse import unquote
from html.parser import HTMLParser
from flask import request,jsonify

class Form(HTMLParser):
 def __init__(self):super().__init__();self.v={};self.checked={};self.sel=None;self.options={}
 def handle_starttag(self,t,attrs):
  a=dict(attrs);n=a.get('name')
  if t=='input' and n:
   if a.get('type','').lower()=='radio':
    if 'checked' in a:self.v[n]=a.get('value','')
   else:self.v[n]=a.get('value','');self.checked[n]='checked' in a
  elif t=='select' and n:self.sel=n;self.options[n]=[]
  elif t=='option' and self.sel:
   val=a.get('value','');self.options[self.sel].append(val)
   if 'selected' in a or self.sel not in self.v:self.v[self.sel]=val
 def handle_endtag(self,t):
  if t=='select':self.sel=None

def install(app,backend):
 secret=secrets.token_bytes(32)
 def snapshot(band,index):
  if band not in ('24','5') or index not in (0,1,2):raise ValueError('AP no permitido; las redes mesh reservadas no se editan.')
  base,_=backend.settings();prefix='wlan' if band=='24' else 'wlan5';primary=index==0
  page=prefix+'_general.cgi?SSID_INDEX=0' if primary else prefix+'_moreap_edit.cgi?EditSSIDIdx='+str(index)
  r=backend.session.get(base+'/cgi-bin/'+page,headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);r.raise_for_status();text=r.text
  f=Form();f.feed(text)
  for name,encoded in re.findall(r'document\.(?:general|moreap_edit)\.([A-Za-z_0-9]+)\.value\s*=\s*decodeURIComponent\("([^"\r\n]*)"\)',text):f.v[name]=unquote(encoded)
  v=f.v
  if v.get('SecMode')!='WPA2PSK' or v.get('EncrypTypeMode') not in ('AES','AESEncryption'):raise ValueError('Este editor conserva WPA2-PSK/AES; otros modos requieren un adaptador adicional.')
  name='SSID' if primary else 'wlSsid';pw='PreSharedKey' if primary else 'wlWpaPsk';timer='Group_Key_Update_Timer' if primary else 'wlWpaGtkRekey'
  for k in (name,pw,timer):
   if k not in v:raise ValueError('El formulario ha cambiado; falta un parámetro obligatorio.')
  if not 8<=len(v[pw])<=63 and not re.fullmatch('[0-9a-fA-F]{64}',v[pw]):raise ValueError('No se pudo recuperar la clave actual; se bloquea el guardado.')
  active='APOn' if band=='24' else ('WlEnbl' if primary else 'WlEnable');hide='HideSSID' if primary else 'wl_hide'
  if active not in f.checked or hide not in f.checked:raise ValueError('No se pudo leer el estado del AP.')
  public={'banda':band,'indice':index,'ssid':v[name],'activo':f.checked[active],'oculto':f.checked[hide],'aislamiento':f.checked.get('Isolation',False),'seguridad':'WPA2-PSK / AES'}
  payload={'SSID':v[name],'PreSharedKey':v[pw],'Group_Key_Update_Timer':v[timer]}
  if band=='24':
   payload.update(saveflag=1,APOn=int(public['activo']),HideSSID=int(public['oculto']),WEP_Key1=v.get('WEP_Key1' if primary else 'wlKeys1',''),AuthMode='WPA2PSK',DefWEPKey=1,EncrypTypeMode='AESEncryption',CurSecurityMode=3,AutoWepKey=int(f.checked.get('Auto_Password',False)))
   if primary:
    channel=re.search(r"var Channel\s*=\s*['\"](\d+)['\"]",text)
    if not channel or not all(k in v for k in ('HtExtcha','WPSConfStatus')):raise ValueError('No se pudieron preservar canal o WPS.')
    payload.update(wlRadio=int(f.checked.get('wlRadio',False)),SSID_INDEX=0,Channel=channel.group(1),HtExtcha=v['HtExtcha'],WPSIsConfigured=0,WPSConfStatus=v['WPSConfStatus'])
   else:
    if 'BssidNum' not in v:raise ValueError('Falta BssidNum.')
    payload.update(IsDelSSID=0,CurSSIDIdx=index,BssidNum=v['BssidNum'],WPA2_Pre_Authentication=int(v.get('wlPreauth','0')=='1'),IoT=int(f.checked.get('IoT',False)),Isolation=int(public['aislamiento']),timeLimit=v.get('time_limit','0') if f.checked.get('time_limit_enable') else 0)
  else:
   payload.update(WpaAuthMode='psk2',BeaconType='11i',WpaEncryMode='AESEncryption')
   if primary:
    channel=re.search(r"var Channel\s*=\s*['\"](\d+)['\"]",text)
    if not channel or not all(k in v for k in ('WPSActiveFlag','EnableSDfs','EnableScs')):raise ValueError('No se pudieron preservar canal, DFS o WPS.')
    payload.update(sysSubmit='Apply',WlEnbl=int(public['activo']),wlRadio=int(f.checked.get('wlRadio',False)),SSID_INDEX=0,EnableHideSsid=int(public['oculto']),Channel=channel.group(1),EnblAutoGenerateKeyPassphrase=int(f.checked.get('AutoGenerateKey',False)),WPSActiveFlag=v['WPSActiveFlag'],EnableSDfs=v['EnableSDfs'],EnableScs=v['EnableScs'])
   else:
    if not all(k in v for k in ('MaxAssoc','MbssMaxNum')):raise ValueError('Faltan parámetros del AP.')
    payload.update(IsDelSSID=0,saveflag=1,WlEnable=int(public['activo']),EnableHideSsid=int(public['oculto']),Isolation=int(public['aislamiento']),MaxAssoc=v['MaxAssoc'],CurSecurityMode=3,WEP_Key1=v.get('wlKeys1',''),EncrypTypeMode='AESEncryption',CurSSIDIdx=index,MbssMaxNum=v['MbssMaxNum'],EnblAutoGenerateKeyPassphrase=int(f.checked.get('Auto_Password',False)))
  token=hmac.new(secret,json.dumps(payload,sort_keys=True).encode(),hashlib.sha256).hexdigest();public['version']=token
  path=prefix+('_general.cgi' if primary else '_moreAP.cgi')
  return public,payload,base+'/cgi-bin/'+path
 @app.get('/api/wifi/editor/<band>/<int:index>')
 def load(band,index):
  try:
   with backend.lock:
    if backend.session is None:return jsonify(error='Conecta al router primero.'),401
    public,_,_=snapshot(band,index);return jsonify(config=public)
  except Exception:return jsonify(error='No se pudo interpretar este AP de forma segura. No se ha cambiado nada.'),502
 @app.post('/api/wifi/editor/<band>/<int:index>')
 def save(band,index):
  d=request.get_json(silent=True)
  if not isinstance(d,dict) or set(d)!={'ssid','activo','oculto','aislamiento','password','version'} or any(type(d[k]) is not bool for k in ('activo','oculto','aislamiento')) or any(not isinstance(d[k],str) for k in ('ssid','password','version')):return jsonify(error='Datos inválidos.'),400
  if not 1<=len(d['ssid'].encode('utf-8'))<=32 or any(ord(c)<32 for c in d['ssid']):return jsonify(error='El SSID debe ocupar de 1 a 32 bytes sin caracteres de control.'),400
  if d['password'] and not (8<=len(d['password'])<=63 and all(32<=ord(c)<127 for c in d['password']) or re.fullmatch('[0-9a-fA-F]{64}',d['password'])):return jsonify(error='Clave WPA2 inválida: 8–63 caracteres ASCII o 64 hexadecimales.'),400
  try:
   with backend.lock:
    if backend.session is None:return jsonify(error='Conecta al router primero.'),401
    current,payload,url=snapshot(band,index)
    if not hmac.compare_digest(current['version'],d['version']):return jsonify(error='El AP cambió desde la lectura. Vuelve a cargarlo.'),409
    payload['SSID']=d['ssid'];payload['PreSharedKey']=d['password'] or payload['PreSharedKey']
    payload['APOn' if band=='24' else ('WlEnbl' if index==0 else 'WlEnable')]=int(d['activo'])
    payload['HideSSID' if band=='24' else 'EnableHideSsid']=int(d['oculto'])
    if index:payload['Isolation']=int(d['aislamiento'])
    if band=='24' and index==0:payload['WPSIsConfigured']=int(d['ssid']!=current['ssid'] or bool(d['password']))
    if d['password']:
     payload['AutoWepKey' if band=='24' else 'EnblAutoGenerateKeyPassphrase']=0
    resp=backend.session.post(url,data=payload,headers={'Referer':url},timeout=25);resp.raise_for_status()
    after,verified_payload,_=snapshot(band,index)
    if verified_payload['PreSharedKey']!=payload['PreSharedKey']:return jsonify(error='El router no confirmó la clave solicitada. Revisa antes de reintentar.'),502
    if any(after[k]!=d[k] for k in ('ssid','activo','oculto')) or (index and after['aislamiento']!=d['aislamiento']):return jsonify(error='No se pudo confirmar el resultado. Actualiza antes de reintentar.'),502
    return jsonify(ok=True,config=after)
  except Exception:return jsonify(error='Resultado no confirmado; puede haberse interrumpido la sesión al cambiar Wi-Fi. Reconecta y consulta antes de reintentar.'),502
 return snapshot
