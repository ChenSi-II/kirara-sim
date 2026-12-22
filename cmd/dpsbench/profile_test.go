package main

import (
	"math"
	"reflect"
	"testing"
)

const profileParty = `
options iteration=4 duration=120 swap_delay=12 hitlag=true;
target lvl=100 resist=0.1;
energy every interval=360,361 amount=1;
yanfei char lvl=100/100 cons=6 talent=10,10,10;
yanfei add weapon="thewidsith" refine=5 lvl=90/90;
yanfei add set="gildeddreams" count=4;
yanfei add stats atk=311 atk%=0.19836 cd=0.9254 cr=0.7737 em=305.381 er=0.11016 hp=4780 pyro%=0.466;
pingmo char lvl=90/90 cons=6 talent=10,10,10;
pingmo add weapon="carpio" refine=1 lvl=90/90;
yelan char lvl=90/90 cons=0 talent=10,10,10;
yelan add weapon="favoniuswarbow" refine=5 lvl=90/90;
nicole char lvl=90/90 cons=2 talent=10,10,10;
nicole add weapon="skywardatlas" refine=1 lvl=90/90;
active nicole;
nicole skill;
pingmo skill[particles=4,particle_delay=100], burst;
yelan skill, burst;
yanfei burst, charge, skill, attack, charge;
while 1 {
  if .yanfei.skill.ready { yanfei skill; }
  yanfei attack:2, charge;
}
`

func TestProfileDoesNotChangeSimulation(t *testing.T) {
	q := request{Config: profileParty, N: 4, Seed: 14800, Goal: "vaporize", Detail: true}
	old, err := trial(q)
	if err != nil {
		t.Fatal(err)
	}
	q.Profile = true
	q.Timing = true
	q.Schedule = true
	out, err := trial(q)
	if err != nil {
		t.Fatal(err)
	}
	p := out.Profile
	out.Profile = nil
	if len(out.Windows) != q.N {
		t.Fatal("missing per-sample timing")
	}
	dmg, casts, hits, vapes := 0., 0, 0, 0
	for _, row := range out.Windows {
		for _, v := range row {
			dmg += v.Amount
			casts += len(v.Bursts)
			hits += v.Hits
			vapes += v.Vapes
		}
	}
	if casts != old.Members[0].Bursts || hits != old.Hits || vapes != old.Success ||
		math.Abs(dmg-old.Members[0].Damage) > 1e-5 {
		t.Fatal("visit totals differ from simulation")
	}
	if len(out.Schedule) != q.N {
		t.Fatal("missing action traces")
	}
	inputs := 0
	delays := map[string]int{}
	for _, row := range out.Schedule {
		for slot, timeline := range row {
			for i, input := range timeline.Inputs {
				if input.Frame < 0 || input.Frame > 7200 || (i > 0 && input.Frame < timeline.Inputs[i-1].Frame) {
					t.Fatal("unordered action traces")
				}
				if slot == 0 && input.Action == "burst" {
					inputs++
				}
			}
			for _, d := range timeline.Blocked {
				delays[d.Reason] += d.End - d.Start
			}
		}
	}
	if inputs != casts || !reflect.DeepEqual(delays, old.Wait) {
		t.Fatal("action timeline disagrees with original collector")
	}
	out.Schedule = nil
	out.Windows = nil
	if !reflect.DeepEqual(old, out) {
		t.Fatal("profile changed the underlying run")
	}
	frames := 0
	for i, m := range p.Members {
		sum, excess := 0., 0.
		frames += m.Frames
		for _, h := range m.Groups {
			if h.Slot != i || h.Damage <= 0 || h.Crits > h.Hits || h.Vapes > h.Hits || h.Capped > h.Hits || h.Off > h.Damage {
				t.Fatalf("invalid hit group: %+v", h)
			}
			sum += h.Damage
			excess += h.Excess
		}
		if math.Abs(sum-out.Members[i].Damage) > 1e-5 || math.Abs(excess-out.Members[i].Excess) > 1e-5 {
			t.Fatal("damage accounting mismatch")
		}
	}
	if frames != q.N*120*60 {
		t.Fatalf("on-field frames = %d", frames)
	}
	lead := p.Members[0]
	if lead.Name != "yanfei" || math.Abs(lead.Base["cr"]-.8237) > 1e-6 || lead.Applied["pyro"] == 0 {
		t.Fatalf("incorrect profile: %+v", lead)
	}
	seen, eye := false, false
	for _, h := range lead.Groups {
		switch h.Source {
		case "Charge Attack":
			if h.Seals == 4 {
				seen = true
				if h.Kind != "charged" || h.Capped != h.Hits || math.Abs(h.RawRate/h.CritWeight-1.0237) > 1e-6 {
					t.Fatalf("incorrect four-seal hit: %+v", h)
				}
			}
		case "Blazing Eye (A4)":
			eye = true
			if h.Kind != "charged" || h.Seals != -1 || h.Excess > 0 || math.Abs(h.RawRate/h.CritWeight-.8237) > 1e-6 {
				t.Fatalf("incorrect additional attack: %+v", h)
			}
		}
	}
	if !seen || !eye {
		t.Fatal("missing charged attacks")
	}
}
