const fs=require('fs');const {base,local,config}=require('./experiment.cjs');
(async()=>{
 const b=base();b.i.weapon='dragonsbane';b.i.rolls={em:12,er:20};b.z.rolls={cr:15,cd:9,'def%':8};b.c.rolls={cr:4,cd:20,em:8};const o={zibaiQ:true};
 const old=fs.readFileSync(__dirname+'/../../reports/gcsim-history/zibai-user-seed-probe-20260929/c0-b-columbina-ready/config.gcsim','utf8');
 await local('V-baseline-current',b,{},1000,old);
 await local('V-talents-cons-only',b,{},1000,old.replaceAll('talent=9,9,9','talent=10,10,10').replace('illuga char lvl=90/90 cons=0','illuga char lvl=90/90 cons=6'));
 await local('V-original-weapons',(()=>{let a=JSON.parse(JSON.stringify(b));a.l.weapon='sacrificialbow';return a})(),o,1000);
 await local('V-final-A',b,o,5000);
 await local('V-final-B',b,o,5000);
 await local('V-final-180-nodrops',b,{...o,duration:180},3000,config(b,{...o,duration:180},3000).replace('particle_drop_count=1','particle_drop_count=0'));
 await local('V-final-240',b,{...o,duration:240},2000);
 fs.writeFileSync(__dirname+'/final-build.json',JSON.stringify({build:b,rotation:o},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
