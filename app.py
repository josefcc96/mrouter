from flask import Flask, jsonify, send_from_directory, request
from html.parser import HTMLParser
from pathlib import Path
import hashlib, re, threading, time, ipaddress, json, os, tempfile
import requests, urllib3

ROOT = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=None)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
lock = threading.Lock()
session = None

def settings():
    vals = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v = line.split('=',1); vals[k.strip()] = v.strip().strip('"\'')
    base = vals.get('ROUTER_URL','').rstrip('/')
    if base != 'https://192.168.1.1:8000':
        raise ValueError('La direcciÃ³n del router no coincide con la direcciÃ³n autorizada.')
    if not vals.get('ROUTER_PASSWORD'): raise ValueError('Falta ROUTER_PASSWORD en .env.')
    return base, vals['ROUTER_PASSWORD']

def login():
    global session
    base, password = settings()
    s = requests.Session(); s.verify = False
    url = base + '/cgi-bin/logIn_mhs.cgi'
    page = s.get(url, timeout=10); page.raise_for_status()
    match = re.search(r"var sid\s*=\s*['\"]([^'\"]+)", page.text)
    if not match: raise RuntimeError('No se encontrÃ³ el desafÃ­o de autenticaciÃ³n del router.')
    digest = hashlib.md5((password + ':' + match.group(1)).encode('latin-1')).hexdigest()
    result = s.post(url, data={'sessionKey':'','submitValue':'1','syspasswd':digest,'syspasswd_1':'','leaveBlur':'0'}, headers={'Referer':url},timeout=10)
    result.raise_for_status()
    if 'logIn_mhs_pw_error.cgi' in result.text or 'COOKIE_SESSION_KEY' not in s.cookies:
        raise RuntimeError('El router no aceptÃ³ el inicio de sesiÃ³n. Comprueba .env antes de reintentar.')
    session = s
    return base

class Inputs(HTMLParser):
    def __init__(self): super().__init__(); self.values = {}
    def handle_starttag(self, tag, attrs):
        if tag.lower() != 'input': return
        a = dict(attrs); key = a.get('id') or a.get('name')
        if key and a.get('type','').lower() not in ('password','hidden'):
            self.values[key] = a.get('value','')

@app.before_request
def protect():
    if request.host not in ('127.0.0.1:8765','localhost:8765','127.0.0.1:8766','localhost:8766','router.josec.ddns.net'): return 'Host no permitido', 403
    if request.headers.get('Sec-Fetch-Site') not in (None,'same-origin','none'): return 'Origen no permitido',403
    if request.method == 'POST' and request.headers.get('Origin') not in ('http://127.0.0.1:8765','http://localhost:8765','http://127.0.0.1:8766','http://localhost:8766','https://router.josec.ddns.net'): return 'Origen no permitido',403

@app.after_request
def headers(r):
    r.headers['Cache-Control']='no-store'; r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Content-Security-Policy']="default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'"
    if request.path.startswith('/router-native/'):
        r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; form-action 'self'; object-src 'none'"
        r.headers['X-Frame-Options']='SAMEORIGIN'
    return r

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(); self.tables=[]; self.table=None; self.row=None; self.cell=None; self.skip=0
    def handle_starttag(self, tag, attrs):
        tag=tag.lower(); a=dict(attrs)
        if tag in ('script','style'): self.skip+=1; return
        if self.skip: return
        if tag=='table' and self.table is None: self.table=[]
        elif tag=='tr' and self.table is not None: self.row=[]
        elif tag in ('td','th') and self.row is not None: self.cell=[]
        elif tag=='input' and self.cell is not None and a.get('type','').lower()=='checkbox': self.cell.append('SÃ­' if 'checked' in a else 'No')
    def handle_data(self,data):
        if not self.skip and self.cell is not None: self.cell.append(data)
    def handle_endtag(self,tag):
        tag=tag.lower()
        if tag in ('script','style') and self.skip: self.skip-=1; return
        if self.skip: return
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split())); self.cell=None
        elif tag=='tr' and self.row is not None:
            if any(self.row): self.table.append(self.row)
            self.row=None
        elif tag=='table' and self.table is not None:
            self.tables.append(self.table); self.table=None

READ_PAGES={
  'wan':('/cgi-bin/broadband.cgi','GPON Connections Table'),
  'reservas':('/cgi-bin/dhcp_static_list.cgi','Reservas DHCP'),
  'puertos':('/cgi-bin/port_forwarding_list.cgi','Reglas de redirecciÃ³n de puertos'),
  'activacion':('/cgi-bin/port_Triggering_list.cgi','ActivaciÃ³n de puertos'),
  'upnp':('/cgi-bin/current_upnp_table.cgi','Asignaciones UPnP activas'),
}
@app.get('/api/table/<name>')
def get_table(name):
    if name not in READ_PAGES: return jsonify(error='SecciÃ³n no disponible.'),404
    try:
        with lock:
            base,_=settings()
            if session is None: return jsonify(error='ConÃ©ctate primero.'),401
            path,title=READ_PAGES[name]
            r=session.get(base+path,headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);r.raise_for_status()
            parser=Tables();parser.feed(r.text.replace('id="list_table>', 'id="list_table">'))
            if not parser.tables: return jsonify(error='No se pudo interpretar la tabla del router.'),502
            return jsonify(title=title,rows=parser.tables[0])
    except (requests.RequestException,ValueError,OSError) as e: return jsonify(error=str(e)),502

class RouterInputs(HTMLParser):
    def __init__(self): super().__init__(); self.fields={}
    def handle_starttag(self,tag,attrs):
        if tag.lower()=='input':
            a=dict(attrs); name=a.get('name')
            if name: self.fields[name]=a.get('value','')

class DhcpRows(HTMLParser):
    def __init__(self): super().__init__(); self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='tr': self.row=[]
        elif tag=='td' and self.row is not None: self.cell=[]
        elif tag=='img' and self.cell is not None and 'StaticDHCP_Status_icon' in a.get('id',''):
            self.cell.append('activo' if 'i_active_on' in a.get('src','') else 'inactivo')
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag=='td' and self.cell is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            if len(self.row)>=4 and self.row[0].isdigit():self.rows.append({'id':int(self.row[0]),'activa':self.row[1]=='activo','mac':self.row[2].upper(),'ip':self.row[3]})
            self.row=None

def get_dhcp(base):
    r=session.get(base+'/cgi-bin/dhcp_static_list.cgi',headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);r.raise_for_status()
    if 'editClick' not in r.text and 'MAC Address' not in r.text: raise RuntimeError('No se pudo leer la lista de reservas; verifica la sesión.')
    p=DhcpRows();p.feed(r.text);return p.rows

@app.get('/api/dhcp')
def dhcp_list():
    try:
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();return jsonify(reservas=get_dhcp(base))
    except (requests.RequestException,RuntimeError,ValueError,OSError) as e:return jsonify(error=str(e)),502

@app.post('/api/dhcp')
def dhcp_save():
    try:
        d=request.get_json(silent=True)
        if not isinstance(d,dict) or set(d)!={'accion','reserva','original'} or d['accion'] not in ('crear','editar','eliminar'):return jsonify(error='Solicitud no válida.'),400
        action=d['accion'];item=d['reserva'];original=d['original']
        if not isinstance(item,dict) or set(item)!={'ip','mac','activa'} or type(item['activa']) is not bool or not isinstance(item['ip'],str) or not isinstance(item['mac'],str):return jsonify(error='Datos de reserva no válidos.'),400
        try: ip=str(ipaddress.IPv4Address(item['ip']))
        except ipaddress.AddressValueError:return jsonify(error='Dirección IPv4 no válida.'),400
        mac=item['mac'].upper()
        if not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',mac) or int(mac[:2],16)&1 or mac=='00:00:00:00:00:00':return jsonify(error='MAC no válida o no unicast.'),400
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();rows=get_dhcp(base)
            if action!='crear':
                if not isinstance(original,dict) or original not in rows:return jsonify(error='La reserva cambió o ya no existe. Actualiza la lista.'),409
                current=original
            else: current=None
            if action!='eliminar':
                for row in rows:
                    if current and row['id']==current['id']:continue
                    if row['ip']==ip or row['mac']==mac:return jsonify(error='La IP o la MAC ya tienen una reserva.'),409
                form=session.get(base+'/cgi-bin/staticDHCP_add.cgi?addFlag=1',headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);form.raise_for_status();inputs=RouterInputs();inputs.feed(form.text);f=inputs.fields
                try:
                    net=ipaddress.IPv4Network(f['uiViewIPAddr']+'/'+f['uiViewNetMask'],strict=False); addr=ipaddress.IPv4Address(ip)
                    if addr not in net or addr in (net.network_address,net.broadcast_address,ipaddress.IPv4Address(f['uiViewIPAddr'])):return jsonify(error='La IP debe ser una dirección utilizable de la LAN y distinta del router.'),400
                    for suffix in ('','2'):
                        if f.get('option60Flag'+('_2' if suffix else ''))=='Yes' and f.get('ConPool'+suffix+'StartIp') and f.get('ConPool'+suffix+'EndIp') and ipaddress.IPv4Address(f['ConPool'+suffix+'StartIp'])<=addr<=ipaddress.IPv4Address(f['ConPool'+suffix+'EndIp']):return jsonify(error='La IP pertenece a un rango DHCP condicional del router.'),400
                except (KeyError,ValueError):return jsonify(error='No se pudo verificar la red LAN del router.'),502
                if action=='crear':
                    if not f.get('emptyEntry','').isdigit() or int(f['emptyEntry'])<=0:return jsonify(error='No hay capacidad disponible o no se pudo determinar.'),409
                    data={'emptyEntry':f['emptyEntry'],'addFlag':'1','editFlag':'0','editNum':'','delnum':'NULL','active':int(item['activa']),'IpAddr':ip,'MACAddr':mac}
                else:data={'addFlag':'0','editFlag':'1','editNum':current['id'],'delnum':'NULL','active':int(item['activa']),'IpAddr':ip,'MACAddr':mac}
            else:data={'addFlag':'0','editFlag':'0','delnum':current['id']}
            resp=session.post(base+'/cgi-bin/staticDHCP.cgi',data=data,headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);resp.raise_for_status()
            after=get_dhcp(base)
            found=any(r['ip']==ip and r['mac']==mac and r['activa']==item['activa'] for r in after)
            if (action=='eliminar' and any(r['ip']==current['ip'] and r['mac']==current['mac'] for r in after)) or (action!='eliminar' and not found):return jsonify(error='El router no confirmó el cambio. Actualiza la lista antes de reintentar.'),502
            return jsonify(ok=True,reservas=after)
    except (requests.RequestException,RuntimeError,ValueError,OSError) as e:return jsonify(error='No se pudo confirmar el resultado: '+str(e)),502

class PortRows(HTMLParser):
    def __init__(self):super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='tr':self.row=[]
        elif tag=='td' and self.row is not None:self.cell=[]
        elif tag=='img' and self.cell is not None and 'PortForwarding_Active_' in a.get('id',''):self.cell.append('activo' if 'i_active_on' in a.get('src','') else 'inactivo')
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag=='td' and self.cell is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            if len(self.row)>=8 and self.row[0].isdigit():
                try:self.rows.append({'id':int(self.row[0])-1,'activa':self.row[1]=='activo','nombre':self.row[2],'externo_inicio':int(self.row[3]),'externo_fin':int(self.row[4]),'interno_inicio':int(self.row[5]),'interno_fin':int(self.row[6]),'ip':self.row[7]})
                except ValueError:raise RuntimeError('Una regla tiene puertos no interpretables.')
            self.row=None

class ProtocolSelect(HTMLParser):
    def __init__(self):super().__init__();self.in_select=False;self.protocol=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='select' and a.get('name')=='PortRule_Protocol':self.in_select=True
        if tag=='option' and self.in_select and 'selected' in a:self.protocol=a.get('value')
    def handle_endtag(self,tag):
        if tag=='select':self.in_select=False

def get_ports(base):
    h={'Referer':base+'/cgi-bin/indexmain.cgi'};r=session.get(base+'/cgi-bin/port_forwarding_list.cgi',headers=h,timeout=10);r.raise_for_status()
    if 'list_table' not in r.text:raise RuntimeError('No se pudo leer la lista de reglas NAT.')
    p=PortRows();p.feed(r.text)
    for row in p.rows:
        r=session.get(base+'/cgi-bin/portForwarding_edit.cgi',params={'reloadFlag':'1','editnum':row['id']},headers=h,timeout=10);r.raise_for_status();q=ProtocolSelect();q.feed(r.text)
        if q.protocol not in ('ALL','TCP','UDP'):raise RuntimeError('No se pudo leer el protocolo de una regla NAT.')
        row['protocolo']=q.protocol
    return p.rows

@app.get('/api/ports')
def ports_list():
    try:
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();return jsonify(reglas=get_ports(base))
    except (requests.RequestException,RuntimeError,ValueError,OSError) as e:return jsonify(error=str(e)),502

@app.post('/api/ports')
def ports_save():
    try:
        d=request.get_json(silent=True)
        if not isinstance(d,dict) or set(d)!={'accion','regla','original'} or d['accion'] not in ('crear','editar','eliminar'):return jsonify(error='Solicitud no válida.'),400
        action=d['accion'];item=d['regla'];original=d['original'];keys={'activa','nombre','externo_inicio','externo_fin','interno_inicio','interno_fin','ip','protocolo'}
        if not isinstance(item,dict) or set(item)!=keys or type(item['activa']) is not bool or not isinstance(item['nombre'],str) or item['protocolo'] not in ('ALL','TCP','UDP') or not isinstance(item['ip'],str):return jsonify(error='Datos de regla no válidos.'),400
        if any(type(item[k]) is not int or not 1<=item[k]<=65535 for k in ('externo_inicio','externo_fin','interno_inicio','interno_fin')) or item['externo_fin']<item['externo_inicio'] or item['interno_fin']<item['interno_inicio'] or item['externo_fin']-item['externo_inicio']!=item['interno_fin']-item['interno_inicio']:return jsonify(error='Rangos inválidos: usa puertos de 1 a 65535 y rangos interno y externo del mismo tamaño.'),400
        try:ip=str(ipaddress.IPv4Address(item['ip']))
        except ipaddress.AddressValueError:return jsonify(error='Dirección IPv4 no válida.'),400
        if not item['nombre'].strip() or len(item['nombre'])>20:return jsonify(error='El nombre debe tener entre 1 y 20 caracteres.'),400
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();rows=get_ports(base)
            if action!='crear':
                if not isinstance(original,dict) or original not in rows:return jsonify(error='La regla cambió o ya no existe. Actualiza la lista.'),409
                current=original
            else:current=None
            if action!='eliminar':
                for row in rows:
                    if current and row['id']==current['id']:continue
                    if item['externo_inicio']<=row['externo_fin'] and item['externo_fin']>=row['externo_inicio']:return jsonify(error='El rango externo se solapa con una regla existente.'),409
                if any(item['externo_inicio']<=port<=item['externo_fin'] for port in (80,8000,22)):return jsonify(error='El router reserva ese rango para administración remota (80, 8000 o 22).'),400
                if item['protocolo']!='UDP' and any(item['externo_inicio']<=port<=item['externo_fin'] for port in (7547,5060)):return jsonify(error='El router reserva ese puerto TCP para gestión o telefonía.'),400
                h={'Referer':base+'/cgi-bin/indexmain.cgi'};r=session.get(base+'/cgi-bin/staticDHCP_add.cgi?addFlag=1',headers=h,timeout=10);r.raise_for_status();f=RouterInputs();f.feed(r.text)
                try:
                    net=ipaddress.IPv4Network(f.fields['uiViewIPAddr']+'/'+f.fields['uiViewNetMask'],strict=False);addr=ipaddress.IPv4Address(ip)
                    if addr not in net or addr in (net.network_address,net.broadcast_address,ipaddress.IPv4Address(f.fields['uiViewIPAddr'])):return jsonify(error='La IP destino debe ser un dispositivo de la LAN.'),400
                except (KeyError,ValueError):return jsonify(error='No se pudo verificar la LAN del router.'),502
                if action=='crear':
                    r=session.get(base+'/cgi-bin/portForwarding_add.cgi',headers=h,timeout=10);r.raise_for_status();m=re.search(r'var currentRuleNumber\s*=\s*(\d+)',r.text)
                    if not m or int(m.group(1))!=len(rows) or len(rows)>=80:return jsonify(error='No se pudo verificar el índice o la capacidad de reglas.'),409
                    index=int(m.group(1))
                else:index=current['id']
                data={'reloadFlag':'1','editFlag':'1','ruleindex':index,'PortRule_Active':'Yes' if item['activa'] else 'No','start_port':item['externo_inicio'],'end_port':item['externo_fin'],'appName':item['nombre'].strip(),'Addr':ip,'PortRule_Protocol':item['protocolo'],'oStart':item['interno_inicio'],'oEnd':item['interno_fin'],'NAT_VCIndex':''}
            else:data={'reloadFlag':'1','delFlag':'1','delnum':current['id']}
            r=session.post(base+'/cgi-bin/portForwarding.cgi',data=data,headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);r.raise_for_status();after=get_ports(base)
            expected={**item,'nombre':item['nombre'].strip(),'ip':ip}
            found=any({k:r[k] for k in keys}==expected for r in after)
            if (action=='eliminar' and any({k:r[k] for k in keys}=={k:current[k] for k in keys} for r in after)) or (action!='eliminar' and not found):return jsonify(error='El router no confirmó el cambio. Actualiza antes de reintentar.'),502
            return jsonify(ok=True,reglas=after)
    except (requests.RequestException,RuntimeError,ValueError,OSError) as e:return jsonify(error='No se pudo confirmar el resultado: '+str(e)),502

@app.get('/api/clientes')
def clients_list():
    try:
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();h={'Referer':base+'/cgi-bin/indexmain.cgi'};sources=[];errors=[]
            paths=[('Mapa general','/cgi-bin/connection_table_list.cgi')]+[(f'Wi-Fi {band} · SSID {i+1}',f'/cgi-bin/{prefix}_staionInfo_list{suffix}.cgi') for band,prefix in [('2,4 GHz','wlan'),('5 GHz','wlan5')] for i,suffix in enumerate(('','1','2','3'))]
            for title,path in paths:
                try:
                    r=session.get(base+path,headers=h,timeout=8);r.raise_for_status();parser=Tables();parser.feed(r.text+'</table>')
                    if not parser.tables or not parser.tables[0] or not any('MAC Address' in cell for cell in parser.tables[0][0]):raise RuntimeError('La respuesta no contiene la tabla esperada.')
                    rows=parser.tables[0][1:]; entries=[]
                    for row in rows:
                        if title=='Mapa general':
                            if len(row)<6 or not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',row[5]):continue
                            entries.append({'nombre':row[1],'ip':row[2],'mac':row[5].upper(),'tipo':'Sin identificar','ipv6_local':row[3],'ipv6_global':row[4]})
                        else:
                            if len(row)<6 or not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',row[1]):continue
                            entries.append({'nombre':'','ip':row[2],'mac':row[1].upper(),'tipo':title,'velocidad':row[3],'senal':row[4],'asociado':row[5]})
                    sources.append({'nombre':title,'dispositivos':entries})
                except (requests.RequestException,RuntimeError,ValueError) as e:errors.append({'fuente':title,'error':str(e)})
            if not sources:return jsonify(error='No se pudo consultar ninguna tabla de clientes.',errores=errors),502
            return jsonify(fuentes=sources,errores=errors,timestamp=int(time.time()))
    except (ValueError,OSError) as e:return jsonify(error=str(e)),502

ALIASES_FILE = ROOT / 'data' / 'client_aliases.json'

def read_aliases():
    if not ALIASES_FILE.exists():return {}
    data=json.loads(ALIASES_FILE.read_text(encoding='utf-8'))
    if not isinstance(data,dict):raise ValueError('El archivo de alias no tiene un formato válido.')
    return data

@app.get('/api/clientes/alias')
def list_aliases():
    try:
        with lock:return jsonify(alias=read_aliases())
    except (ValueError,OSError) as e:return jsonify(error='No se pudieron leer los alias: '+str(e)),500

@app.post('/api/clientes/alias')
def save_alias():
    d=request.get_json(silent=True)
    if not isinstance(d,dict) or set(d)!={'mac','nombre'} or not isinstance(d['mac'],str) or not isinstance(d['nombre'],str):return jsonify(error='Datos no válidos.'),400
    mac=d['mac'].upper().strip();nombre=d['nombre'].strip()
    if not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',mac) or len(nombre)>60 or any(ord(c)<32 for c in nombre):return jsonify(error='La MAC o el nombre no son válidos (máximo 60 caracteres).'),400
    try:
        with lock:
            data=read_aliases()
            if nombre:data[mac]=nombre
            else:data.pop(mac,None)
            ALIASES_FILE.parent.mkdir(parents=True,exist_ok=True)
            temp_name=None
            try:
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=ALIASES_FILE.parent,delete=False) as f:
                    temp_name=f.name;json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
                os.replace(temp_name,ALIASES_FILE)
            finally:
                if temp_name and os.path.exists(temp_name):os.unlink(temp_name)
            return jsonify(ok=True,alias=data)
    except (ValueError,OSError) as e:return jsonify(error='No se pudo guardar el nombre: '+str(e)),500

class WifiInputs(HTMLParser):
    def __init__(self):super().__init__();self.items={}
    def handle_starttag(self,tag,attrs):
        if tag.lower()=='input':
            a=dict(attrs);name=a.get('name','')
            if name in ('SSID','APOn','HideSSID'):self.items[name]={'value':a.get('value',''),'checked':'checked' in a}

class WifiApRows(HTMLParser):
    def __init__(self):super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='tr':self.row=[]
        elif tag=='td' and self.row is not None:self.cell=[]
        elif tag=='img' and self.cell is not None and 'Active_status_icon' in a.get('id',''):self.cell.append('activo' if 'i_active_on' in a.get('src','') else 'inactivo')
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag=='td' and self.cell is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            if len(self.row)>=4 and self.row[0].isdigit():self.rows.append({'indice':int(self.row[0]),'estado':self.row[1],'ssid':self.row[2],'seguridad':self.row[3]})
            self.row=None

@app.get('/api/wifi/aps')
def wifi_aps():
    try:
        with lock:
            if session is None:return jsonify(error='Conéctate primero.'),401
            base,_=settings();h={'Referer':base+'/cgi-bin/indexmain.cgi'};result=[];errors=[]
            for band,prefix in [('2,4 GHz','wlan'),('5 GHz','wlan5')]:
                try:
                    r=session.get(base+'/cgi-bin/'+prefix+'_general.cgi?SSID_INDEX=0',headers=h,timeout=10);r.raise_for_status();inputs=WifiInputs();inputs.feed(r.text)
                    if 'SSID' not in inputs.items:raise RuntimeError('No se encontró el SSID principal.')
                    main={'indice':0,'estado':('activo' if inputs.items['APOn']['checked'] else 'inactivo') if 'APOn' in inputs.items else 'no indicado','ssid':inputs.items['SSID']['value'],'oculta':inputs.items.get('HideSSID',{}).get('checked'),'seguridad':'No consultada'}
                    r=session.get(base+'/cgi-bin/'+prefix+'_moreAP.cgi',headers=h,timeout=10);r.raise_for_status();rows=WifiApRows();rows.feed(r.text)
                    if not rows.rows:raise RuntimeError('No se pudo interpretar la lista de AP adicionales.')
                    result.append({'banda':band,'aps':[main]+rows.rows})
                except (requests.RequestException,RuntimeError,ValueError) as e:errors.append({'banda':band,'error':str(e)})
            if not result:return jsonify(error='No se pudieron leer los puntos de acceso.',errores=errors),502
            return jsonify(bandas=result,errores=errors,timestamp=int(time.time()))
    except (ValueError,OSError) as e:return jsonify(error=str(e)),502

@app.get('/api/modules')
def router_modules():
    try:
        with lock:
            if session is None:return jsonify(error='Conecta al router primero.'),401
            base,_=settings();r=session.get(base+'/cgi-bin/menuJson.cgi',headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10);r.raise_for_status();menu=r.json()
            result=[]
            group_names={'network':'Red avanzada','security':'Seguridad','voip':'Telefonía VoIP','systemMonitoring':'Monitorización','maintenance':'Mantenimiento'}
            labels={'broadband':'WAN avanzada','wireless':'Wi-Fi 2,4 GHz avanzado','wireless5G':'Wi-Fi 5 GHz avanzado','wirelessEasyMesh':'EasyMesh','wirelessScheduling':'Programación Wi-Fi','homeNetworking':'LAN avanzada','routing':'Enrutamiento','qos':'Calidad de servicio (QoS)','nat':'NAT avanzado','IP Tunnel':'Túneles IP','Dynamic DNS':'DNS dinámico','filter':'Filtros','firewall':'Firewall','certificates':'Certificados','sip':'SIP','phone':'Teléfono','callrule':'Reglas de llamadas','log':'Registros','trafficStatus':'Tráfico de red','VoIPStatus':'Estado VoIP','userAccount':'Cuentas de usuario','system':'Sistema','time':'Fecha y hora','logSetting':'Configuración de registros','firewareUpgrade':'Firmware','backupRestore':'Copias y restauración','reboot':'Reinicio','remotemgmt':'Gestión remota','disagnostic':'Diagnóstico','GPONPassword':'Credenciales GPON'}
            for group,item in menu.items():
                if not isinstance(item,dict):continue
                for key,child in item.get('submenu',{}).items():
                    slug=re.sub(r'[^a-z0-9]+','-',(group+'-'+key).lower()).strip('-')
                    result.append({'ruta':'/modulos/'+slug,'titulo':labels.get(key,child.get('title',key)),'grupo':group_names.get(group,item.get('title',group)),'menu':group+'-'+key,'tab':1 if key=='nat' else 0})
            return jsonify(modulos=result)
    except (requests.RequestException,ValueError,OSError):return jsonify(error='No se pudo leer el catálogo de módulos del router.'),502

@app.get('/modulos/<path:module>')
def native_module_page(module):return send_from_directory(ROOT / 'static','index.html')

@app.get('/<any(lan,clientes,dhcp,wan,puertos,upnp,activacion,wifi,avanzado):page>')
@app.get('/')
def index(page=None): return send_from_directory(ROOT / 'static','index.html')
@app.get('/logo-mi-router.png')
def brand_logo():return send_from_directory(ROOT / 'static','logo-mi-router-v1.png')
@app.get('/<any(app.js,style.css):name>')
def asset(name): return send_from_directory(ROOT / 'static',name)
@app.post('/api/session')
def ensure_session():
    try:
        with lock:
            base,_=settings()
            valid=False
            if session is not None:
                page=session.get(base+'/cgi-bin/lanSetup.cgi',headers={'Referer':base+'/cgi-bin/indexmain.cgi'},timeout=10)
                page.raise_for_status()
                valid='uiViewIPAddr' in page.text
            if not valid:login()
        return jsonify(ok=True)
    except (requests.RequestException,RuntimeError,ValueError,OSError):
        return jsonify(error='No se pudo conectar con el router. Comprueba la conexión y las credenciales antes de reintentar.'),502

@app.post('/api/connect')
def connect():
    try:
        with lock: login()
        return jsonify(ok=True)
    except (requests.RequestException, RuntimeError, ValueError, OSError) as e:
        return jsonify(ok=False,error=str(e)),502
@app.get('/api/lan')
def lan():
    try:
        with lock:
            base,_ = settings()
            if session is None: return jsonify(error='ConÃ©ctate primero.'),401
            r=session.get(base+'/cgi-bin/lanSetup.cgi',timeout=10); r.raise_for_status()
            if 'uiViewIPAddr' not in r.text: return jsonify(error='La sesiÃ³n del router expirÃ³. Vuelve a conectar.'),401
            parser=Inputs(); parser.feed(r.text)
            fields={'direccion':'uiViewIPAddr','mascara':'uiViewNetMask','inicio_pool':'StartIp','tamano_pool':'PoolSize','concesion':'dhcp_LeaseTime','dns_primario':'PrimaryDns_value','dns_secundario':'SecondDns_value'}
            return jsonify(values={k:parser.values.get(v) for k,v in fields.items()}, timestamp=int(time.time()))
    except (requests.RequestException, ValueError, OSError) as e: return jsonify(error=str(e)),502

import sys
import wifi_editor
import native_router
native_router.install(app, sys.modules[__name__])
wifi_snapshot = wifi_editor.install(app, sys.modules[__name__])

if __name__ == '__main__': app.run(host='127.0.0.1',port=8765,debug=False)
