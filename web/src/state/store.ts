import {DEFAULT, demoSimulation} from '../model.js';
import type {Scenario, Simulation} from '../model.js';

export type Mode = 'local' | 'server';
export type Workspace = 'lab' | 'editions' | 'research';
export interface Edition {id:string; time:string; result?:Simulation}
export interface State {
  mode:Mode; view:Workspace; scenario:Scenario; result:Simulation; resultMode:Mode;
  revision:number; resultRevision:number; editions:Edition[];
  research:'idle'|'running';
}
type Listener = (state:Readonly<State>, previous:Readonly<State>) => void;
export function createStore(initial = DEFAULT) {
  const scenario=structuredClone(initial), listeners=new Set<Listener>();
  let state:State={mode:'local',view:'lab',scenario,result:demoSimulation(scenario),resultMode:'local',
    revision:0,resultRevision:0,editions:[],research:'idle'};
  function merge(next:Partial<State>) {
    const previous=state;state={...state,...next};
    for(const fn of listeners)fn(state,previous);
  }
  return {
    get current():Readonly<State>{return state},
    get fresh():boolean{return state.mode===state.resultMode&&state.resultRevision===state.revision},
    setMode(mode:Mode){if(mode!==state.mode)merge({mode,revision:state.revision+1,editions:[]})},
    setView(view:Workspace){if(view!==state.view)merge({view})},
    changeAssumptions(change:(draft:Scenario)=>void){
      const draft=structuredClone(state.scenario);change(draft);
      merge({scenario:draft,revision:state.revision+1});
    },
    submit(result:Simulation,mode:Mode,revision:number):boolean{
      if(mode!==state.mode||revision!==state.revision)return false;
      merge({result,resultMode:mode,resultRevision:revision});return true;
    },
    setEditions(editions:Edition[]){merge({editions})},
    setResearch(research:State['research']){merge({research})},
    subscribe(listener:Listener){listeners.add(listener);return ()=>{listeners.delete(listener)}},
  };
}
export type Store = ReturnType<typeof createStore>;
