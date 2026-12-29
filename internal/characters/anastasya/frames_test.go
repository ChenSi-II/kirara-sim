package anastasya

import (
	"slices"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

func TestAnastasyaPrismCreationAndRefresh(t *testing.T) {
	c, _, _ := setup(t, 0)
	target := c.Combat.PrimaryTarget().(*enemy.Enemy)
	createOrRefresh := func() {
		target.SetAuraDurability(info.ReactionModKeyCryo, 25, 0)
		target.React(&info.AttackEvent{Info: info.AttackInfo{Element: attributes.Electro, Durability: 25}})
	}
	checkStacks := func(want float64) {
		t.Helper()
		if got := c.Flags.Custom[reactable.PolestarFieldStacksKey]; got != want {
			t.Fatalf("prism at %d has %v stacks, want %v", c.F, got, want)
		}
	}
	createOrRefresh()
	checkStacks(1)
	tick(t, c, 60)
	createOrRefresh()
	tick(t, c, 179)
	checkStacks(1)
	tick(t, c, 1)
	checkStacks(2)
	target.React(&info.AttackEvent{Info: info.AttackInfo{Element: attributes.Cryo, Durability: 25}})
	tick(t, c, 180) // the refreshed prism expires at 60 + 360
	createOrRefresh()
	checkStacks(1)
}

func TestMercyAndCrownTimeline(t *testing.T) {
	c, ch, _ := setup(t, 0)
	var first, second []int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		switch args[1].(*info.AttackEvent).Info.Abil {
		case "Crown Cryo 1":
			first = append(first, c.F)
		case "Crown Cryo 2":
			second = append(second, c.F)
		}
	}, "crown-timeline")
	e, err := ch.Skill(nil)
	if err != nil || e.Frames(action.ActionBurst) != 35 || e.Frames(action.ActionSwap) != 40 {
		t.Fatalf("tap E: %v, %v", e, err)
	}
	tick(t, c, 1300)
	want := []int{162, 280, 399, 519, 638, 757, 877, 995, 1117, 1233}
	if !slices.Equal(first, want) || len(second) != len(want) {
		t.Fatalf("crown hits %v / %v", first, second)
	}
	for i, f := range second {
		if f != first[i]+10 {
			t.Fatalf("pair %d at %d/%d", i, first[i], f)
		}
	}
}

func TestGloryInputAndReleaseTimeline(t *testing.T) {
	c, ch, _ := setup(t, 0)
	var normals, cryo, stars []int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		ai := args[1].(*info.AttackEvent).Info
		switch {
		case strings.HasPrefix(ai.Abil, "Glory Normal"):
			normals = append(normals, c.F)
		case ai.Abil == "Annihilation 1 Cryo":
			cryo = append(cryo, c.F)
		case ai.AttackTag == attacks.AttackTagDirectStellarConduct:
			stars = append(stars, c.F)
		}
	}, "glory-timeline")
	exec := func(a action.Action, k keys.Char, p map[string]int) {
		t.Helper()
		if err := c.Player.ReadyCheck(a, k, p); err != nil {
			t.Fatalf("%v unavailable at %d: %v", a, c.F, err)
		}
		if err := c.Player.Exec(a, k, p); err != nil {
			t.Fatal(err)
		}
	}
	c.Flags.IgnoreBurstEnergy = true
	exec(action.ActionSkill, keys.Anastasya, map[string]int{"hold": 1})
	tick(t, c, 51)
	exec(action.ActionBurst, keys.Anastasya, nil)
	tick(t, c, 110)
	for i, length := range []int{17, 42, 29, 69, 30} {
		exec(action.ActionAttack, keys.Anastasya, nil)
		if i == 4 && ch.sealedUntil[1] != 330 {
			t.Fatalf("N5 input should reduce remaining seal to 12f, expires at %d", ch.sealedUntil[1])
		}
		tick(t, c, length)
	}
	// Use the last slot every time. Each stage frees the lowest slot.
	for stage, length := range []int{45, 46, 107} {
		exec(action.ActionSwap, keys.Fischl, nil)
		for slot, k := range []keys.Char{keys.Albedo, keys.Jean, keys.Fischl} {
			if ch.OverridesSwap(k) != (slot > stage) {
				t.Fatalf("wrong slot %d after stage %d", slot+2, stage+1)
			}
		}
		tick(t, c, length-1)
		if !c.Player.IsAnimationLocked(action.ActionAttack) {
			t.Fatalf("stage %d ended too early", stage+1)
		}
		tick(t, c, 1)
	}
	if !slices.Equal(normals, []int{173, 190, 206, 232, 261, 280, 289, 330, 337, 349}) ||
		!slices.Equal(cryo, []int{356, 364, 368, 377, 381}) ||
		!slices.Equal(stars, []int{163, 385, 422, 520}) || c.F != 546 {
		t.Fatalf("normals %v, slashes %v, stars %v, end %d", normals, cryo, stars, c.F)
	}
}

func TestGloryTimeoutDoesNotGrantRelease(t *testing.T) {
	c, ch, _ := setup(t, 6)
	ch.Skill(map[string]int{"hold": 1})
	ch.Burst(nil)
	if !ch.c6Glory {
		t.Fatal("missing C6 release")
	}
	ch.shortenSeals(1512)
	if ch.c6Glory || !ch.releaseAvailable() {
		t.Fatal("unsealing should replace the free C6 strike")
	}
	tick(t, c, 941)
	if !ch.OverridesSwap(keys.Jean) {
		t.Fatal("lost release before QB expiry")
	}
	tick(t, c, 1)
	if ch.releaseAvailable() || ch.OverridesSwap(keys.Jean) || ch.CheckSwap(keys.Jean) != nil {
		t.Fatal("release or seal survived QB")
	}
	if err := c.Player.Exec(action.ActionSwap, keys.Jean, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 20)
	if ch.glory {
		t.Fatal("Glory survived an actual swap")
	}
}

func TestGloryHitlagDelaysSealAndReleaseDeadline(t *testing.T) {
	c, ch, _ := setup(t, 0)
	ch.Skill(map[string]int{"hold": 1})
	ch.Burst(nil)
	ch.shortenSeals(1512 - 120)
	tick(t, c, 115)
	ch.ApplyHitlag(0, 10)
	tick(t, c, 14)
	if ch.CheckSwap(keys.Jean) == nil || ch.releaseAvailable() {
		t.Fatal("hitlag should keep teammates sealed through frame 129")
	}
	tick(t, c, 1)
	if !ch.OverridesSwap(keys.Jean) || ch.shareUntil[1] != 130+480 {
		t.Fatal("release and the eight-second honor timer should start at frame 130")
	}
	tick(t, c, 951-c.F)
	if !ch.OverridesSwap(keys.Jean) {
		t.Fatal("lost release before the extended burst ended")
	}
	tick(t, c, 1)
	if ch.paused || ch.OverridesSwap(keys.Jean) {
		t.Fatal("burst should end at frame 952 after ten frames of hitlag")
	}
}

func TestMercyEntryLockAndBuffExpiry(t *testing.T) {
	c, ch, hits := setup(t, 0)
	ch.Skill(nil)
	ch.Burst(nil)
	if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 90)
	ch.shortenSeals(1089)
	if ch.releaseUntil[0] != c.F+683 {
		t.Fatal("wrong Triumph window")
	}
	if err := c.Player.Exec(action.ActionSwap, keys.Anastasya, nil); err != nil {
		t.Fatal(err)
	}
	for c.Player.Active() != 0 && c.F < 120 {
		tick(t, c, 1)
	}
	start := c.F
	tick(t, c, 35)
	if !c.Player.IsAnimationLocked(action.ActionAttack) || len(hits["Stellar Edict Triumph"]) != 0 {
		t.Fatalf("early Triumph after swap at %d", start)
	}
	tick(t, c, 1)
	if c.Player.IsAnimationLocked(action.ActionAttack) || len(hits["Stellar Edict Triumph"]) != 1 {
		t.Fatalf("missing Triumph at %d", c.F)
	}
	attack := info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarConduct}
	tick(t, c, 1361-c.F)
	if ch.ReactBonus(attack) == 0 {
		t.Fatal("Triumph prematurely removed the team bonus")
	}
	tick(t, c, 1)
	if ch.ReactBonus(attack) != 0 {
		t.Fatal("team bonus survived frame 1362")
	}
}
