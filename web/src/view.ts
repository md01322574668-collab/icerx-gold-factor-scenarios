export function byId<T extends HTMLElement>(id:string):T{return document.getElementById(id) as T;}
export const input=(id:string)=>byId<HTMLInputElement>(id);
export const select=(id:string)=>byId<HTMLSelectElement>(id);
export const button=(id:string)=>byId<HTMLButtonElement>(id);
export const message=(e:unknown)=>e instanceof Error?e.message:'Unexpected error.';
export function put(id:string,value:string){byId(id).textContent=value;}
export function table(target:HTMLElement,headers:string[],data:string[][]){
  const t=document.createElement('table'),head=t.createTHead().insertRow(),body=t.createTBody();
  for(const label of headers){
    const h=document.createElement('th');h.scope='col';h.textContent=label;head.append(h);
  }
  for(const values of data){
    const row=body.insertRow();for(const v of values)row.insertCell().textContent=v;
  }
  target.replaceChildren(t);
}
