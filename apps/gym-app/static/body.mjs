// Coordinates identify approximate regions, not physiological recovery.
const regions={
  Front:[['Anterior delts',29,38],['Chest',48,49],['Biceps',22,63],['Quads',40,112],['Adductors',54,104],['Elbow flexors',75,75]],
  Back:[['Rear delts',71,38],['Upper traps',48,34],['Upper back',46,49],['Lats',60,62],['Triceps',25,63],['Spinal erectors',48,75],['Glutes',56,92],['Hamstrings',41,116],['Calves',58,143]]
};
const outline='M39 30 Q48 35 57 30 L69 32 Q76 35 77 43 L84 70 85 86 Q82 91 78 84 L68 55 65 77 69 94 66 125 64 157 54 159 52 128 49 105 46 128 43 159 33 157 32 127 28 95 32 77 30 55 20 84 Q15 91 15 83 L17 69 23 43 Q24 35 31 33 Z';
export function bodyMap(side,stats){
  return '<svg class="body-map" viewBox="0 0 100 166" role="img" aria-label="'+side+' muscle map. Numbered regions correspond to the list."><g class="silhouette"><ellipse cx="49" cy="17" rx="10" ry="13"/><path d="'+outline+'"/></g>'+
    regions[side].map(([name,x,y],i)=>'<g class="'+(stats.get(name)?.direct?'trained':'region')+'"><circle cx="'+x+'" cy="'+y+'" r="5.5"/><text x="'+x+'" y="'+(y+2.4)+'">'+(i+1)+'</text></g>').join('')+'</svg>';
}
export const regionNames=side=>regions[side].map(([name])=>name);
