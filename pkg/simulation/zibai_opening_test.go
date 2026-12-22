package simulation_test

import (
	"fmt"
	"slices"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/simulation"
)

// Times are relative to the first skill input. Use the real action queue and
// Radiance gain so that a forced recast or a wait for resources is observable.
func TestZibaiOpenings(t *testing.T) {
	const (
		ea         = "zibai skill, attack;"
		eEa        = "zibai skill, skill, attack;"
		byRadiance = "zibai skill; if .zibai.radiance >= 70 { zibai skill; } zibai attack;"
	)
	for _, tc := range []struct {
		mode, cons     int
		hitlag         bool
		script         string
		skills, stride []int
		normal, hit    int
	}{
		{0, 1, true, ea, []int{0}, nil, 28, 39},
		{0, 1, true, eEa, []int{0, 28}, []int{58, 64}, 77, 88},
		{0, 1, false, eEa, []int{0, 28}, []int{58, 62}, 73, 84},
		{0, 1, true, byRadiance, []int{0, 28}, []int{58, 64}, 77, 88},
		{0, 0, true, byRadiance, []int{0}, nil, 28, 39},
		{1, 1, true, ea, []int{0}, nil, 48, 66},
		{1, 1, true, eEa, []int{0, 48}, []int{66, 82}, 96, 114},
		{1, 1, true, byRadiance, []int{0, 48}, []int{66, 82}, 96, 114},
		{1, 0, true, byRadiance, []int{0}, nil, 48, 66},
	} {
		t.Run(fmt.Sprintf("community=%d/C%d/hitlag=%t/%s", tc.mode, tc.cons, tc.hitlag, tc.script), func(t *testing.T) {
			input := fmt.Sprintf(`
options duration=4 hitlag=%t;
target lvl=90 resist=.1 pos=0,1;
zibai char +params=[community_frames=%d] lvl=90/90 cons=%d talent=10,10,10;
zibai add weapon="dullblade" refine=1 lvl=90/90;
active zibai;
%s`, tc.hitlag, tc.mode, tc.cons, tc.script)
			file := ast.NewFile()
			cfg, program, err := parser.New(file, input).Parse()
			if err != nil || len(cfg.Errors) != 0 {
				t.Fatalf("parse: %v %v", err, cfg.Errors)
			}
			c, err := simulation.NewCore(1, false, cfg)
			if err != nil {
				t.Fatal(err)
			}
			evaluator, err := eval.NewEvaluator(file, program, c)
			if err != nil {
				t.Fatal(err)
			}
			sim, err := simulation.New(cfg, evaluator, c)
			if err != nil {
				t.Fatal(err)
			}
			var skills, stride, normals, hits []int
			var start int
			c.Events.Subscribe(event.OnSkill, func(...any) {
				if len(skills) == 0 {
					start = c.F
				}
				skills = append(skills, c.F-start)
			}, "opening-skill")
			c.Events.Subscribe(event.OnAttack, func(...any) {
				normals = append(normals, c.F-start)
				if tc.cons == 1 {
					ch := c.Player.ActiveChar()
					radiance, err := ch.Condition([]string{"radiance"})
					if err != nil {
						t.Fatal(err)
					}
					// Only an explicit Stride should have spent the initial 100.
					if (radiance == 100.0) != (len(tc.stride) == 0) {
						t.Errorf("unexpected Radiance before N1: %v", radiance)
					}
				}
			}, "opening-normal")
			c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
				a := args[1].(*info.AttackEvent).Info
				switch a.AttackTag {
				case attacks.AttackTagElementalArt, attacks.AttackTagDirectLunarCrystallize:
					stride = append(stride, c.F-start)
				case attacks.AttackTagNormal:
					if a.Element != attributes.Geo {
						t.Errorf("expected Lunar Phase Shift normal, got %v", a.Element)
					}
					hits = append(hits, c.F-start)
				}
			}, "opening-hits")
			if _, err := sim.Run(); err != nil {
				t.Fatal(err)
			}
			if !slices.Equal(skills, tc.skills) || !slices.Equal(stride, tc.stride) ||
				!slices.Equal(normals, []int{tc.normal}) || !slices.Equal(hits, []int{tc.hit}) {
				t.Fatalf("skills %v, stride hits %v, N1 inputs %v, N1 hits %v; want %v, %v, [%d], [%d]",
					skills, stride, normals, hits, tc.skills, tc.stride, tc.normal, tc.hit)
			}
		})
	}
}
