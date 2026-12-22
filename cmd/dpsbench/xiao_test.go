package main

import (
	"fmt"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/simulation"
)

// Use the regular simulation API so a second target is legal in the negative
// control. The public dpsbench protocol remains strictly single-target.
func TestXiaoFeatherRefresh(t *testing.T) {
	for _, test := range []struct {
		name                       string
		cons                       int
		extra, off, strict, clouds bool
		want                       int
	}{
		{"one_target_minor_rite", 6, false, false, false, false, 12},
		{"one_target_clouds", 6, false, false, false, true, 12},
		{"one_target_strict_window", 6, false, false, true, false, 8},
		{"one_target_no_rite", 6, false, true, false, false, 0},
		{"two_targets_no_rite", 6, true, true, false, false, 12},
		{"one_target_c5", 5, false, false, false, false, 0},
	} {
		t.Run(test.name, func(t *testing.T) {
			config := "options iteration=1 duration=120 swap_delay=12 hitlag=true;\ntarget lvl=100 resist=0.1;\n"
			if test.extra {
				config += "target lvl=100 resist=0.1;\n"
			}
			config += "energy every interval=360,361 amount=1;\n"
			config += fmt.Sprintf("xiao char lvl=90/90 cons=%d talent=10,10,10;\n", test.cons)
			config += "xiao add weapon=\"primordialjadewingedspear\" refine=1 lvl=90/90;\n"
			config += "xianyun char lvl=90/90 cons=1 talent=10,10,10"
			if test.off {
				config += " +params=[qixuan=0]"
			}
			config += `;
xianyun add weapon="skywardatlas" refine=1 lvl=90/90;
faruzan char lvl=90/90 cons=6 talent=10,10,10;
faruzan add weapon="favoniuswarbow" refine=5 lvl=90/90;
bennett char lvl=90/90 cons=6 talent=10,10,10;
bennett add weapon="skywardblade" refine=1 lvl=90/90;
`
			if test.clouds {
				config += "active xianyun; xianyun burst;\n"
			} else {
				config += "active xiao;\n"
			}
			// Spend all three normal charges. A successful first follow-up
			// within ten seconds cannot come from the natural recharge timer.
			config += "xiao skill:3, burst;\n"
			for range 4 {
				config += "xiao jump, high_plunge;\n"
				for n := range 3 {
					guard := ".xiao.skill.ready"
					if test.strict || n < 2 {
						guard += " && .xiao.status.xiao-c6 > 0"
					}
					config += "if " + guard + " { xiao skill; }\n"
				}
			}
			config += "while 1 { wait(45); }"
			file := ast.NewFile()
			conf, program, err := parser.New(file, config).Parse()
			if err != nil || len(conf.Errors) > 0 {
				t.Fatalf("parse: %v %v", err, conf.Errors)
			}
			core, err := simulation.NewCore(12345, false, conf)
			if err != nil {
				t.Fatal(err)
			}
			evaluator, err := eval.NewEvaluator(file, program, core)
			if err != nil {
				t.Fatal(err)
			}
			sim, err := simulation.New(conf, evaluator, core)
			if err != nil {
				t.Fatal(err)
			}
			actor := core.Player.Chars()[0]
			if actor.MinorRite == test.off {
				t.Fatal("wrong rite state")
			}
			hit := -1
			counts := [4]int{}
			windows := 0
			var frames []int
			var charges []int
			core.Events.Subscribe(event.OnActionExec, func(args ...any) {
				if args[0].(int) != 0 {
					return
				}
				switch args[1].(action.Action) {
				case action.ActionHighPlunge:
					hit++
				case action.ActionSkill:
					if hit < 0 {
						return
					}
					counts[hit]++
					if actor.StatusIsActive("xiao-c6") {
						windows++
					}
					frames = append(frames, core.F)
					charges = append(charges, actor.Charges(action.ActionSkill))
				}
			}, "test-xiao")
			if _, err = sim.Run(); err != nil {
				t.Fatal(err)
			}
			t.Logf("landings=%d follow-ups=%v frames=%v within buff=%d remaining charges=%v", hit+1, counts, frames, windows, charges)
			if hit != 3 || len(frames) != test.want {
				t.Fatalf("expected %d skills after four plunges", test.want)
			}
			for _, n := range counts {
				if n != test.want/4 {
					t.Errorf("uneven follow-ups %v", counts)
				}
			}
			if !test.off && test.cons == 6 && (windows != 8 || !test.strict && charges[2] != 0) {
				t.Fatalf("expected two free casts and optional third charge, got windows=%d charges=%v", windows, charges)
			}
		})
	}
}
