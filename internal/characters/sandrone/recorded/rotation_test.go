package recorded

import (
	"math"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

func TestSweepApplicationsAndSharedParticles(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	ch.ParticleDelay = 0
	var particles, sweeps, rays []int
	c.Events.Subscribe(event.OnParticleReceived, func(args ...any) {
		if args[0].(character.Particle).Num != 1 {
			t.Error("expected one particle")
		}
		particles = append(particles, c.F)
	}, "shot-particles")
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		switch args[1].(*info.AttackEvent).Info.Abil {
		case "Faggio Resolution Sweep":
			sweeps = append(sweeps, c.F)
		case "Faggio Condensing Ray":
			rays = append(rays, c.F)
		case "Prism Shot 2":
			t.Error("second prism applied Cryo")
		}
	}, "shot-applications")
	if err := c.Player.Exec(action.ActionSkill, keys.Sandrone, nil); err != nil {
		t.Fatal(err)
	}
	advanceTo(t, c, 37)
	if err := c.Player.Exec(action.ActionCharge, keys.Sandrone, map[string]int{"rays": 3}); err != nil {
		t.Fatal(err)
	}
	advanceTo(t, c, 260)
	checkFrames(t, particles, []int{36, 191})
	checkFrames(t, sweeps, []int{69, 171})
	checkFrames(t, rays, []int{133})
}

func TestBurstBeamUsesFinisher(t *testing.T) {
	for i, want := range []float64{5.9544, 3.9696, 5.9544} {
		c, ch, _ := setupTiming(t, 0)
		ch.Talents.Burst = 10
		if i == 1 {
			c.StarReactions.SuperconductActive = true
		}
		if i == 2 {
			c.Events.Emit(event.OnStarDiffusion, c.Combat.PrimaryTarget(), &info.AttackEvent{})
		}
		var mult float64
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			ai := args[1].(*info.AttackEvent).Info
			if ai.Abil == "Convective Inhibition Ray" {
				mult = ai.Mult
			}
		}, "finisher")
		ch.Burst(nil)
		advanceTo(t, c, 181)
		if math.Abs(mult-want) > 1e-6 {
			t.Fatalf("variant %d: finisher %.6f, want %.6f", i, mult, want)
		}
	}
}
