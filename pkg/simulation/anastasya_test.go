package simulation_test

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/simulation"
	"testing"
)

func TestAnastasyaScriptGloryReleaseByClickAndSkill(t *testing.T) {
	for _, release := range []string{"anna skill, skill, skill;", "albedo swap; anna skill, skill;"} {
		input := `options duration=25;
target lvl=90 resist=0.1;
anna char lvl=90/90 cons=0 talent=10,10,10;
anna add weapon="huntersbow" refine=1 lvl=90/90;
albedo char lvl=90/90 cons=0 talent=1,1,1;
albedo add weapon="dullblade" refine=1 lvl=90/90;
active anna;
anna skill[hold=1], burst;
anna attack:5;
` + release + `
anna attack;
`
		file := ast.NewFile()
		cfg, program, err := parser.New(file, input).Parse()
		if err != nil {
			t.Fatal(err)
		}
		if len(cfg.Errors) > 0 {
			t.Fatal(cfg.Errors)
		}
		c, err := core.New(core.Opt{Seed: 1})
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
		hits := map[string]int{}
		c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) { a := args[1].(*info.AttackEvent); hits[a.Info.Abil]++ }, "anna-script")
		if _, err = sim.Run(); err != nil {
			t.Fatal(err)
		}
		if hits["Annihilation 1 Cryo"] != 5 || hits["Annihilation 1 Stellar"] != 1 || hits["Annihilation 2 Stellar"] != 1 || hits["Annihilation 3 Stellar"] != 1 {
			t.Fatalf("script %s hits=%v", release, hits)
		}
	}
}
