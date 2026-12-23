import {useEffect, useState} from 'react';
import {Activity, Upload, ScanSearch, RefreshCw, Play, ShieldCheck, Download, Square} from 'lucide-react';

const API='http://127.0.0.1:8000';
async function call(path, options={}) {
  const response=await fetch(API+path, options);
  const data=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(data.detail || 'Request failed');
  return data;
}
export default function App(){
  const [health,setHealth]=useState('Checking');
  const [projects,setProjects]=useState([]);
  const [selected,setSelected]=useState('');
  const [file,setFile]=useState(null);
  const [result,setResult]=useState(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  async function refresh(){try{setHealth('Connected');setProjects(await call('/api/projects'));}catch(e){setHealth('Disconnected');setError(e.message);}}
  useEffect(()=>{refresh();},[]);
  async function action(label,fn){setBusy(true);setError('');setMessage('');setResult(null);try{const data=await fn();setResult(data);setMessage(label+' completed');await refresh();}catch(e){setError(e.message);}finally{setBusy(false);}}
  async function upload(){if(!file)return setError('Choose a ZIP file first.');const form=new FormData();form.append('file',file);await action('Upload and extraction',()=>call('/api/projects/upload',{method:'POST',body:form}));}
  const id=selected;
  function runAction(name,path,method='POST'){return action(name,()=>call(path,{method}));}
  async function download(){try{const response=await fetch(`${API}/api/projects/${id}/download`);if(!response.ok)throw new Error('Download failed');const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='quadcore_migrated_project.zip';a.click();URL.revokeObjectURL(url);setMessage('Download started');}catch(e){setError(e.message);}}
  return <div className="shell">
    <aside><div className="brand"><div className="logo">Q</div><div><b>QUADCORE</b><small>LEGACY MODERNIZATION</small></div></div><div className="nav active"><Activity size={18}/> Dashboard</div><div className="side-note">PROJECT WORKSPACE<br/><span>Analyze · Migrate · Verify</span></div></aside>
    <main><header><div><p className="eyebrow">WORKSPACE / OVERVIEW</p><h1>Modernize with confidence.</h1><p className="sub">Analyze legacy Python projects and generate a FastAPI starter migration.</p></div><div className={'status '+(health==='Connected'?'ok':'bad')}><i/> Backend {health}</div></header>
    <section className="metrics"><div><span>PROJECTS</span><b>{projects.length}</b></div><div><span>BACKEND</span><b>{health}</b></div><div><span>ENGINE</span><b>Python AST</b></div></section>
    <section className="panel"><div className="panel-title"><div><span className="step">01</span><h2>Upload legacy project</h2></div><Upload/></div><p>Choose a ZIP archive containing your Python project. Maximum upload size: 50 MB.</p><div className="upload-row"><input type="file" accept=".zip" onChange={e=>setFile(e.target.files[0])}/><button disabled={busy} onClick={upload}>Upload project</button></div></section>
    <section className="panel"><div className="panel-title"><div><span className="step">02</span><h2>Project pipeline</h2></div><ScanSearch/></div><p>Select an uploaded project, then run each stage in order.</p><select value={selected} onChange={e=>{setSelected(e.target.value);setResult(null);}}><option value="">Select a project</option>{projects.map(p=><option key={p.upload_id} value={p.upload_id}>{p.name} · {p.framework} · {p.upload_id.slice(0,8)}</option>)}</select>
    <div className="actions"><button disabled={!id||busy} onClick={()=>runAction('Analysis',`/api/projects/${id}/analyze`)}><ScanSearch size={16}/> Analyze</button><button disabled={!id||busy} onClick={()=>runAction('Migration',`/api/projects/${id}/migrate`)}><RefreshCw size={16}/> Migrate</button><button disabled={!id||busy} onClick={()=>runAction('Run',`/api/projects/${id}/run`)}><Play size={16}/> Run app</button><button disabled={!id||busy} onClick={()=>runAction('Verification',`/api/projects/${id}/verify`)}><ShieldCheck size={16}/> Verify</button><button disabled={!id||busy} onClick={download}><Download size={16}/> Download ZIP</button><button className="stop" disabled={!id||busy} onClick={()=>runAction('Stop',`/api/projects/${id}/stop`)}><Square size={16}/> Stop</button></div></section>
    {busy&&<div className="notice">Working… please wait.</div>}{message&&<div className="notice success">{message}</div>}{error&&<div className="notice error">{error}</div>}
    {result&&<section className="panel output"><h2>Latest result</h2><pre>{JSON.stringify(result,null,2)}</pre></section>}
    <section className="panel"><div className="panel-title"><h2>Projects</h2><button className="quiet" onClick={refresh}>Refresh</button></div>{projects.length===0?<p>No projects uploaded yet.</p>:<div className="table">{projects.map(p=><div className="project" key={p.upload_id}><div><b>{p.name}</b><small>{p.upload_id}</small></div><span>{p.framework}</span><span>{p.status}</span><button className="quiet" onClick={()=>setSelected(p.upload_id)}>Select</button></div>)}</div>}</section>
    <footer>QUADCORE · New starter implementation · Local development</footer></main></div>;
}
