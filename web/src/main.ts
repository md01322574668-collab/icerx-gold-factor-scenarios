import './style.css';
import {STATIC_ONLY} from './api/client.js';
import {mountPublicScorecard} from './components/PublicScorecard.js';
import {mountScenarioLab} from './components/ScenarioLab.js';
import {mountEditionComparison} from './components/EditionComparison.js';
import {mountResearchStream} from './components/ResearchStream.js';
import {createStore} from './state/store.js';
import type {Workspace} from './state/store.js';
import {input,select} from './view.js';

const store=createStore();
if(STATIC_ONLY){
  select('mode').querySelector('[value=server]')?.remove();
  select('agent-mode').querySelector('[value=llm]')?.remove();
  input('research-question').disabled=true;
}
mountPublicScorecard();
mountScenarioLab(store);
mountEditionComparison(store);
mountResearchStream(store);
select('mode').addEventListener('change',()=>store.setMode(select('mode').value==='server'&&!STATIC_ONLY?'server':'local'));
for(const item of document.querySelectorAll<HTMLButtonElement>('.nav')){
  item.addEventListener('click',()=>{
    const view=item.dataset.view as Workspace;
    for(const region of document.querySelectorAll<HTMLElement>('.view'))region.hidden=region.id!==view;
    for(const nav of document.querySelectorAll('.nav')){
      nav.classList.toggle('selected',nav===item);
      nav.removeAttribute('aria-current');
    }
    item.setAttribute('aria-current','page');
    store.setView(view);
  });
}
