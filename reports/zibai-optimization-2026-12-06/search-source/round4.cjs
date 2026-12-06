const {base,local,config}=require('./experiment.cjs');const clone=x=>JSON.parse(JSON.stringify(x));
(async()=>{
 let b=base();b.i.weapon='dragonsbane';b.i.rolls={em:12,er:20};b.z.rolls={cr:15,cd:9,'def%':8};b.c.rolls={cr:6,cd:18,er:8};const o={zibaiQ:true};
 await local('T00-combined',b,o,400);
 for(const cr of [0,2,4,8]){let a=clone(b);a.c.rolls={cr,cd:24-cr,er:8};await local('T-cCR'+cr,a,o)}
 for(const er of [4,10,12]){let a=clone(b);a.c.rolls={cr:6,cd:Math.min(18,26-er),er,'hp%':32-6-Math.min(18,26-er)-er};await local('T-cER'+er,a,o)}
 for(const em of [4,8]){let a=clone(b);a.c.rolls={cr:6,cd:18,em,er:8-em};await local('T-cEM'+em,a,o)}
 for(const def of [12,16,20]){let a=clone(b);a.l.rolls={'def%':def,cr:Math.min(18,32-def),cd:Math.max(0,14-def)};await local('T-lDEF'+def,a,o)}
 for(const er of [2,4,6]){let a=clone(b);a.z.rolls={cr:15,cd:9-er,er,'def%':8};await local('T-zER'+er,a,o)}
 for(const n of [2,3,5,6])await local('T-normal'+n,b,{...o,normals:n});
 await local('T-aqae',b,{axis:'aqae'});
 await local('T-q-never',b,{});
 await local('T-qe',b,{...o,illugaQE:true});
 await local('T-iAlways',b,{...o,illugaQ:'always'});
 for(const weap of ['favoniuslance','kitaincrossspear']){let a=clone(b);a.i.weapon=weap;if(weap==='favoniuslance')a.i.rolls={em:12,cr:10,er:10};await local('T-i'+weap,a,{...o,illugaQE:weap==='kitaincrossspear'})}
 await local('T-duration180',b,{...o,duration:180},500);
 await local('T-nodrops180',b,{...o,duration:180},500,config(b,{...o,duration:180},500).replace('particle_drop_count=1','particle_drop_count=0'));
 const fav=clone(b);fav.i.weapon='favoniuslance';fav.i.rolls={em:12,cr:10,er:10};await local('T-fav-nodrops180',fav,{...o,duration:180},500,config(fav,{...o,duration:180},500).replace('particle_drop_count=1','particle_drop_count=0'));
 require('fs').writeFileSync(__dirname+'/candidate.json',JSON.stringify({build:b,rotation:o},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
