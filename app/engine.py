"""NetworkX dependency analysis and resource-constrained simulation.
All inputs are exercise assumptions, not operational guidance.
"""
from itertools import permutations
from functools import lru_cache
from random import Random
import networkx as nx
from .catalog import ASSETS
AVAILABLE={"online","backup"}

class NetworkModel:
    def __init__(self,assets):
        self.assets=assets
        self.by_id={a["id"]:a for a in assets}
        if len(self.by_id)!=len(assets):raise ValueError("Duplicate asset IDs")
        self.graph=nx.DiGraph()
        self.graph.add_nodes_from(self.by_id)
        for a in assets:
            if any(p not in self.by_id for p in a["deps"]+a["access"]):raise ValueError("Unknown dependency")
            self.graph.add_edges_from((p,a["id"]) for p in a["deps"])
        if not nx.is_directed_acyclic_graph(self.graph):raise ValueError("Functional dependencies must be acyclic")
        self.order=list(nx.topological_sort(self.graph))
        self.total_weight=sum(a["weight"] for a in assets)
    def prepare(self,reports):
        # A confirmed dependency-related outage may be cleared by an upstream
        # repair without falsely changing physical condition or field evidence.
        return {aid:dict(r,dependency_outage=(r["condition"]=="intact" and r["observed"]=="offline"
                and r.get("outage_cause")=="dependency" and bool(self.by_id[aid]["deps"]))) for aid,r in reports.items()}
    def statuses(self,reports,completions=None,t=0):
        completions=completions or {};out={}
        for aid in self.order:
            r=reports[aid];repaired=aid in completions and completions[aid]<=t
            c="intact" if repaired else r["condition"]
            if c=="unknown":s,why="unknown","Physical condition unconfirmed"
            elif c=="damaged":s,why="damaged","Confirmed physical damage"
            elif c=="blocked":s,why="blocked","Access obstruction confirmed"
            else:
                failed=[p for p in self.graph.predecessors(aid) if out[p]["status"] not in AVAILABLE]
                if failed and r["backup_hours"]>t and r["observed"]=="backup":
                    s,why="backup",f"Temporary backup ({r['backup_hours']-t:g}h left)"
                elif failed:s,why="dependent","Waiting for "+", ".join(self.by_id[p]["name"] for p in failed)
                elif not repaired and r["observed"]=="unknown":s,why="unknown","Operational status unconfirmed"
                elif not repaired and r["observed"]=="offline" and not r.get("dependency_outage",False):
                    s,why="unresolved","Reported offline; cause not verified as dependency failure"
                else:s,why="online","Operating in simulation"
            out[aid]={"status":s,"reason":why}
        return out
    def snapshot(self,reports,completions,t):
        ss=self.statuses(reports,completions,t)
        score=sum(self.by_id[k]["weight"] for k,v in ss.items() if v["status"] in AVAILABLE)
        count=sum(v["status"] in AVAILABLE for v in ss.values())
        return dict(hour=t,available=count,coverage=round(100*score/self.total_weight,1) if self.total_weight else 0,weight=score,statuses=ss)
    def layout(self):
        """Layered DAG layout. Grid rows avoid overlapping node rectangles."""
        if not self.assets:return dict(positions={},width=690,height=230)
        # Include access edges when possible for legibility, not functional propagation.
        visual=self.graph.copy()
        for a in self.assets:
            for p in a["access"]:
                if not visual.has_edge(p,a["id"]) and not nx.has_path(visual,a["id"],p):visual.add_edge(p,a["id"])
        layers=list(nx.topological_generations(visual))
        positions={}
        gapx=232;gapy=104; maxrows=max(map(len,layers))
        width=max(690,len(layers)*gapx+30);height=max(280,maxrows*gapy+44)
        for i,layer in enumerate(layers):
            for j,aid in enumerate(layer):
                positions[aid]=dict(x=width/2+(i-(len(layers)-1)/2)*gapx,y=height/2+(j-(len(layer)-1)/2)*gapy)
        return dict(positions=positions,width=width,height=height)

DEFAULT=NetworkModel(ASSETS)
G=DEFAULT.graph
def prepare_reports(reports):return DEFAULT.prepare(reports)
def snapshot(reports,completions,t):return DEFAULT.snapshot(reports,completions,t)

def simulate(reports,budget,crews,horizon,assets=ASSETS):
    m=NetworkModel(assets);r=m.prepare(reports);by=m.by_id
    candidates=[aid for aid in m.order if r[aid]["condition"] in ("damaged","blocked")]
    backup_events={v["backup_hours"] for v in r.values() if v["observed"]=="backup" and 0<v["backup_hours"]<=horizon}
    @lru_cache(maxsize=16000)
    def avail(comps,t):
        return m.statuses(r,dict(comps),t)
    @lru_cache(maxsize=6000)
    def score(comps):
        times=sorted({0,horizon}|backup_events|{v for _,v in comps})
        total=sum((b-a)*sum(by[k]["weight"] for k,v in avail(comps,a).items() if v["status"] in AVAILABLE) for a,b in zip(times,times[1:]))
        end=sum(by[k]["weight"] for k,v in avail(comps,horizon).items() if v["status"] in AVAILABLE)
        return total,end
    def schedule(order):
        tasks=[];spent=0;slots=[0]*horizon;comps={};remaining=list(order)
        # Retry access-blocked tasks after a prerequisite is scheduled. Each
        # strategy uses the same scheduler and feasibility constraints.
        while remaining:
            pending=[];progress=False
            for aid in remaining:
                v=r[aid];cost,hours,demand=v["cost"],v["hours"],v["crews"]
                if spent+cost>budget or demand>crews or hours>horizon:continue
                key=tuple(sorted(comps.items()))
                accessible=[True]*horizon
                if by[aid]["access"]:
                    cuts=sorted({0,horizon}|backup_events|set(comps.values()))
                    for left,right in zip(cuts,cuts[1:]):
                        ok=all(avail(key,left)[p]["status"] in AVAILABLE for p in by[aid]["access"])
                        accessible[left:right]=[ok]*(right-left)
                for start in range(horizon-hours+1):
                    if not all(accessible[start:start+hours]) or any(slots[h]+demand>crews for h in range(start,start+hours)):continue
                    end=start+hours
                    for h in range(start,end):slots[h]+=demand
                    tasks.append(dict(asset_id=aid,name=by[aid]["name"],start=start,end=end,cost=cost,crews=demand,action="Clear obstruction" if v["condition"]=="blocked" else "Repair damage"))
                    comps[aid]=end;spent+=cost;progress=True
                    break
                else:pending.append(aid)
            if not progress:break
            remaining=pending
        tasks.sort(key=lambda v:(v["start"],v["end"],v["asset_id"]))
        return tasks,spent,comps
    # Compare fixed low-cost and short-duration orders with the same input and resources.
    cheap=sorted(candidates,key=lambda a:(r[a]["cost"],r[a]["hours"],a))
    quick=sorted(candidates,key=lambda a:(r[a]["hours"],r[a]["cost"],a))
    def impact(a):
        return by[a]["weight"]+sum(by[k]["weight"] for k in nx.descendants(m.graph,a))+sum(by[k]["weight"] for k in by if a in by[k]["access"])
    strategic=sorted(candidates,key=lambda a:(-impact(a),r[a]["hours"],a))
    orders=[(),tuple(cheap),tuple(quick),tuple(strategic),tuple(candidates)]
    method="Exhaustive priority/subset enumeration" if len(candidates)<=7 else "Bounded deterministic priority search"
    if len(candidates)<=7:
        from itertools import chain
        search=chain(orders,*(permutations(candidates,n) for n in range(1,len(candidates)+1)))
    else:
        rng=Random(42)
        orders+= [tuple(sorted(candidates,key=lambda a:-impact(a)/max(1,r[a]["cost"]))),tuple(sorted(candidates,key=lambda a:-impact(a)/r[a]["hours"]))]
        for _ in range(140):
            order=candidates.copy();rng.shuffle(order);orders.append(tuple(order));orders.append(tuple(order[:rng.randint(1,len(order))]))
        search=iter(orders)
    best_key=(-1,-1,0);best=([],0,{});seen=set();seen_orders=set()
    for order in search:
        if order in seen_orders:continue
        seen_orders.add(order)
        tasks,spent,comps=schedule(order);keycomps=tuple(sorted(comps.items()))
        if keycomps in seen:continue
        seen.add(keycomps);integral,end=score(keycomps);key=(integral,end,-spent)
        if key>best_key:best_key=key;best=tasks,spent,comps
    tasks,spent,comps=best
    def trace(c):return [m.snapshot(r,c,t) for t in range(horizon+1)]
    timeline=trace(comps);baseline=trace({})
    for task in tasks:
        a=task["end"];before=timeline[a-1]["statuses"];after=timeline[a]["statuses"]
        task["restores"]=[by[k]["name"] for k in m.order if before[k]["status"] not in AVAILABLE and after[k]["status"] in AVAILABLE]
        aid=task["asset_id"];gates=[x for x in by if aid in by[x]["access"]]
        task["why"]=("Enables repair access for "+str(len(gates))+" registered asset(s)." if gates else
                     "Restores modeled downstream services as prerequisites recover." if nx.descendants(m.graph,aid) else
                     "Repairs the directly affected asset; availability depends on its providers.")
    deferred=[]
    for aid in candidates:
        if aid not in comps:
            v=r[aid];reasons=[]
            if v["cost"]>budget-spent:reasons.append("remaining budget")
            if v["crews"]>crews:reasons.append("crew capacity")
            if v["hours"]>horizon:reasons.append("planning horizon")
            deferred.append(dict(asset_id=aid,name=by[aid]["name"],reason="Limited by "+", ".join(reasons) if reasons else "Not selected under modeled access, time and service-hour objective"))
    def compare(key,label,sched):
        ts,cost,cs=sched;data=trace(cs);service_hours,_=score(tuple(sorted(cs.items())))
        return dict(key=key,label=label,spent=cost,service_hours=service_hours,available=data[-1]["available"],coverage=data[-1]["coverage"],completion=max(cs.values(),default=0),tasks=[t["name"] for t in ts],timeline=[{"hour":s["hour"],"coverage":s["coverage"]} for s in data])
    strategies=[compare("optimized","Dependency-aware search",best),compare("low_cost","Lowest cost first",schedule(cheap)),compare("shortest","Shortest repair first",schedule(quick)),compare("none","No repairs",([],0,{}))]
    return dict(initial=timeline[0],final=timeline[-1],timeline=timeline,baseline=baseline,tasks=tasks,deferred=deferred,spent=spent,budget=budget,crews=crews,horizon=horizon,evaluated=len(seen),
                service_hours=best_key[0],baseline_service_hours=score(())[0],completion=max(comps.values(),default=0),
                unknown=[by[k]["name"] for k,v in timeline[-1]["statuses"].items() if v["status"] in {"unknown","unresolved"}],
                strategies=strategies,method=method,objective="Maximize weighted available service-hours, then final weighted availability, then minimize cost. Exact within enumerated schedules for <=7 tasks; bounded search otherwise.")
