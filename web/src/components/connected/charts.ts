import {init,use} from 'echarts/core';
import type {EChartsType} from 'echarts/core';
import {CustomChart,LineChart} from 'echarts/charts';
import {DataZoomComponent,GridComponent,TooltipComponent} from 'echarts/components';
import {SVGRenderer} from 'echarts/renderers';

use([CustomChart,LineChart,DataZoomComponent,GridComponent,TooltipComponent,SVGRenderer]);
export function mount(el:HTMLElement):EChartsType {
  const chart=init(el,undefined,{renderer:'svg'});
  el.dataset.renderEngine='echarts';
  const resize=new ResizeObserver(entries=>{
    if(entries.some(e=>e.contentRect.width>0&&e.contentRect.height>0)) chart.resize();
  });
  resize.observe(el);return chart;
}

export const muted='#bcb9ad';
export const gridColor='#3b3c33';
export const highlight='#f3cc77';
export const font="SFMono-Regular, Consolas, monospace";

export function hoveredIndex(value:unknown){
  const first=Array.isArray(value)?value[0]:value;
  return typeof first?.dataIndex==='number'?first.dataIndex:-1;
}
