import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, Select, StatCard, StatGrid } from "../../components/common/ui";
import { videos } from "./demoVideos";
import "./audienceDemo.css";

const shows = [...new Set(videos.map(v => v.show))].sort();
const sparsha = shows.find(s => s.endsWith("SPARSHA"))!;
const requests = ["Explicit content request", "Implicit content request", "Content change preference"];
const targets = {P:"Programme / production",S:"Story / pairing",C:"Fictional character",A:"Actor / acting",R:"Contestant / performance",J:"Judging",V:"Voting",H:"Host",G:"Guest / singer",M:"Song / arrangement",U:"Other / unspecified"};
const sentiments = ["Praise", "Criticism", "Neutral", "Mixed", "Unclear"];
const sum = (nums:number[]) => nums.reduce((a,b)=>a+b,0);
const demand = (v:typeof videos[number]) => sum(requests.map(k=>v.counts[k] ?? 0));
const names = ["Chamara Weerasinghe","Chamara Ranawaka"];

export function AudienceDemo(){
  const [show,setShow] = useState(sparsha);
  const [episode,setEpisode] = useState("");
  const catalogue = videos.filter(v=>v.show===show);
  const scope = episode ? [catalogue[Number(episode)]] : catalogue;
  const count = (key:string)=>sum(scope.map(v=>v.counts[key] ?? 0));
  const total = sum(scope.map(v=>sum(Object.values(v.counts))));
  const asked = sum(scope.map(demand));
  const rows = Object.entries(targets).map(([code,label])=>{
    const values = [..."+-0~?"].map(s=>sum(scope.map(v=>v.pairs[code+s] ?? 0)));
    return {label,values,n:sum(values)};
  }).filter(r=>r.n).sort((a,b)=>b.n-a.n);
  const top = catalogue.map((v,i)=>({v,i})).filter(({v})=>demand(v)>0).sort((a,b)=>demand(b.v)-demand(a.v));
  return <div className="c2-page ademo">
    <header className="c2-stack">
      <div className="c2-row"><span className="c2-kicker">Audience insights · {catalogue[0].channel}</span>
        <Link to="/component-2">Show full research view</Link></div>
      <h1>Programme feedback</h1>
      <div className="ad-filters">
        <Select id="ad-show" label="Programme" value={show} onChange={s=>{setShow(s);setEpisode("");}} options={shows.map(value=>({value,label:value}))}/>
        <Select id="ad-episode" label="Episode or video" value={episode} onChange={setEpisode} options={[{value:"",label:"All videos ("+catalogue.length+")"},...catalogue.map((v,i)=>({value:String(i),label:v.title}))]}/>
      </div>
      <p className="provenance">AI-labelled pilot · 1,900 sampled comments across 14 programmes. No live collection. Counts describe this sample only.</p>
    </header>
    <StatGrid label="Programme totals">
      <StatCard label="Comments" value={total} hint={scope.length+" sampled video"+(scope.length===1?"":"s")}/>
      <StatCard label="Content demand" value={asked} hint={(100*asked/total).toFixed(1)+"% of comments"}/>
      <StatCard label="Change preferences" value={count(requests[2])} hint="Included in content demand"/>
      <StatCard label="Most discussed" value={rows[0].label} hint={rows[0].n+" comments"}/>
    </StatGrid>
    <div className="c2-two">
      <Card title={show===sparsha?"Guest requests to review":"Where to start"}>
        {show===sparsha ? <div className="c2-stack">
          {names.map(name=>{
            const matches=scope.filter(v=>v.guests[name]);
            const n=sum(matches.map(v=>v.guests[name]));
            return <details key={name}><summary>{name} · {n} {n===1?"account":"accounts"}</summary>
              {matches.length===0 && <p>No matching requests in this video.</p>}
              {matches.map(v=><button className="ad-video" key={catalogue.indexOf(v)} onClick={()=>setEpisode(String(catalogue.indexOf(v)))}>{v.title} · {v.guests[name]} request(s)</button>)}
            </details>;
          })}
          <p>{!episode && "Eight distinct accounts requested these guests. Three requested both. "}Two names tracked by spelling variants. Check later appearances before booking.</p>
        </div> : <div className="c2-stack"><h3>{rows[0].label}</h3><p>{rows[0].values[0]} praise · {rows[0].values[1]} criticism · {rows[0].values[3]} mixed</p>
        <p>{asked ? "Review the requested changes and content ideas in the selected videos." : "No clear content requests in this sample."} Mentions may refer to other seasons or programmes.</p></div>}
      </Card>
      <Card title="What viewers asked for"><div className="c2-stack">
        {requests.map(k=><div key={k}><div className="c2-row"><span>{k}</span><strong>{count(k)}</strong></div><div className="ad-track"><i style={{width:(100*count(k)/(asked||1))+"%"}}/></div></div>)}
        <small>Share of {asked} demand comments · {count("No content demand")} without demand · {count("Unclear")} unclear</small>
      </div></Card>
    </div>
    <Card title="Who or what received feedback?"><div className="c2-stack">
      <div className="ad-key">{sentiments.map((s,i)=><span key={s}><i className={"ad-"+i}/>{s}</span>)}</div>
      {rows.map(r=><div key={r.label} className="ad-line"><strong>{r.label} ({r.n})</strong>
        <div><div className="ad-track">{r.values.map((v,i)=><i key={i} className={"ad-"+i} style={{width:100*v/r.n+"%"}}/>)}</div>
        <small>{r.values.map((v,i)=>v?sentiments[i]+" "+v:"").filter(Boolean).join(" · ")}</small></div></div>)}
      <p className="provenance">Each bar shows sentiment within a target. One comment can mention multiple targets.</p>
    </div></Card>
    <Card title="Videos with content demand">
      {episode && <button className="button" onClick={()=>setEpisode("")}>Show all videos</button>}
      <p>Programme ranking by sampled demand count. Select a video to filter the dashboard.</p>
      {top.length===0 && <p>No demand identified.</p>}
      {top.map(({v,i})=><button key={i} className="ad-video" aria-pressed={episode===String(i)} onClick={()=>{setEpisode(String(i));window.scrollTo(0,0);}}><span>{v.title}</span><strong>{demand(v)} of {sum(Object.values(v.counts))}</strong></button>)}
    </Card>
    <div className="c2-row"><Link to="/component-2?view=results">Experiment results</Link><Link to="/component-2?view=earlier">Earlier research demo</Link></div>
  </div>;
}
