const {base,local}=require('./experiment.cjs');const clone=x=>JSON.parse(JSON.stringify(x));
(async()=>{
 let b=base();b.i.weapon='dragonsbane';b.i.rolls={em:12,er:20};b.z.rolls={cr:15,cd:9,'def%':8};b.c.rolls={cr:6,cd:18,em:8};const o={zibaiQ:true};
 await local('U00-combined-em',b,o,1000);
 for(const cr of [2,4,8]){let a=clone(b);a.c.rolls={cr,cd:24-cr,em:8};await local('U-ccr'+cr,a,o,300)}
 for(const em of [12,16,20]){let a=clone(b);a.c.rolls={cr:6,cd:26-em,em};await local('U-cem'+em,a,o,300)}
 for(const em of [4,8]){let a=clone(b);a.l.rolls={cr:18,cd:6,'def%':8-em,em};await local('U-lem'+em,a,o,300)}
 for(const weapon of ['favoniuslance','kitaincrossspear','moonpiercer','prospectorsshovel']){
  let a=clone(b);a.i.weapon=weapon;if(weapon==='favoniuslance')a.i.rolls={em:12,cr:10,er:10};await local('U-i'+weapon,a,{...o,illugaQE:weapon==='kitaincrossspear'},300);
 }
 await local('U-normal3',b,{...o,normals:3},300);
 await local('U-aqae',b,{axis:'aqae'},300);
 for(const strides of [3,5])await local('U-strides'+strides,b,{...o,strides},300);
 await local('U-columbinaQnever',b,{...o,columbinaQ:'never'},300);
 await local('U-linnea5',b,{...o,taps:5},300);
 await local('U-long180',b,{...o,duration:180},1000);
 await local('U-long240',b,{...o,duration:240},1000);
})().catch(e=>{console.error(e);process.exitCode=1});
