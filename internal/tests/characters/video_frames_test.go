package characters

import (
	"slices"
	"testing"

	_ "github.com/genshinsim/gcsim/internal/characters/vesna"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func TestDanicaGuardBurstAndSwap(t *testing.T) {
	c, e, _ := enhancedCore(t, 2, nil, keys.Danica, keys.Diona)
	c.Flags.IgnoreBurstEnergy = true
	setTestField(c, true)
	g := traceGauge(t, c, e, attributes.Electro)
	late := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 12, R: 1}})
	c.Combat.AddEnemy(late)
	other := traceGauge(t, c, late, attributes.Electro)
	var hits []int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		if args[0] == e && args[1].(*info.AttackEvent).Info.ActorIndex == 0 {
			hits = append(hits, c.F)
		}
	}, "guardian-hits")
	if err := c.Player.Exec(action.ActionSkill, keys.Danica, nil); err != nil {
		t.Fatal(err)
	}
	for _, next := range []struct {
		frame int
		act   action.Action
		key   keys.Char
	}{{60, action.ActionBurst, keys.Danica}, {166, action.ActionSwap, keys.Diona}} {
		enhancedAdvance(c, next.frame-c.F-1)
		if !c.Player.IsAnimationLocked(next.act) {
			t.Fatalf("%v unlocked early at %d", next.act, c.F)
		}
		enhancedAdvance(c, 1)
		if err := c.Player.ReadyCheck(next.act, next.key, nil); err != nil {
			t.Fatalf("%v at %d: %v", next.act, c.F, err)
		}
		if err := c.Player.Exec(next.act, next.key, nil); err != nil {
			t.Fatal(err)
		}
	}
	enhancedAdvance(c, 14)
	late.SetPos(info.Point{X: 1})
	enhancedAdvance(c, 58)
	if c.Player.Active() != 1 || !slices.Equal(hits, []int{45, 168, 175, 184, 190, 238}) {
		t.Fatalf("active %d, EA-Q hits %v", c.Player.Active(), hits)
	}
	g.check(t, []info.Durability{25, 25, 25}, []int{45, 168, 238}, []int{175, 190})
	other.check(t, []info.Durability{25, 25}, []int{238}, []int{184})
}

func TestDanicaGuardSnapshotsAttackAtBurstInput(t *testing.T) {
	c, _, ch := enhancedCore(t, 2, nil, keys.Danica, keys.Diona)
	setTestField(c, true)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 60)
	ally := c.Player.ByIndex(1)
	base := ally.TotalAtk()
	buff := make([]float64, attributes.EndStatType)
	buff[attributes.ATK] = 400
	ch.AddStatMod(character.StatMod{
		Base: modifier.NewBase("temporary-attack", 30), AffectedStat: attributes.ATK,
		Amount: func() []float64 { return buff },
	})
	// Burst level 10 grants 10% ATK capped at 400, doubled by C1.
	want := base + 2*min(400, .1*ch.TotalAtk())
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	closeEnh(t, ally.TotalAtk(), want)
	enhancedAdvance(c, 30)
	closeEnh(t, ally.TotalAtk(), want)
	enhancedAdvance(c, 1217-30)
	closeEnh(t, ally.TotalAtk(), want)
	enhancedAdvance(c, 1)
	closeEnh(t, ally.TotalAtk(), base)
}

func TestDanicaSwapInGuardAndCoordinate(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Danica, keys.Diona)
	var hits []int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		if args[1].(*info.AttackEvent).Info.ActorIndex == 0 {
			hits = append(hits, c.F)
		}
	}, "danica-timing")
	var particles float64
	c.Events.Subscribe(event.OnParticleReceived, func(args ...any) { particles += args[0].(character.Particle).Num }, "anchor-particles")
	ch.ParticleDelay = 0
	a, _ := ch.Skill(nil)
	if a.Frames(action.ActionSwap) != 46 {
		t.Fatal("normal E must allow swap at 46")
	}
	enhancedAdvance(c, 46)
	c.Player.SetActive(1)
	hit := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 1, Element: attributes.Cryo}}
	for _, f := range []int{46, 52, 135, 136} {
		enhancedAdvance(c, f-c.F)
		c.Events.Emit(event.OnEnemyDamage, e, hit, 1., false)
	}
	enhancedAdvance(c, 8)
	if !slices.Equal(hits, []int{27, 53, 143}) {
		t.Fatalf("opener and coordinated hits %v", hits)
	}
	if err := c.Player.Exec(action.ActionSwap, keys.Danica, nil); err != nil {
		t.Fatal(err)
	}
	for c.Player.Active() == 1 && c.F < 200 {
		enhancedAdvance(c, 1)
	}
	start := c.F
	enhancedAdvance(c, 59)
	if !c.Player.IsAnimationLocked(action.ActionBurst) {
		t.Fatal("early Q after swap-in EA")
	}
	enhancedAdvance(c, 1)
	if c.Player.IsAnimationLocked(action.ActionBurst) || !c.Player.IsAnimationLocked(action.ActionAttack) {
		t.Fatal("EA -> Q should cancel 17f earlier than an attack")
	}
	enhancedAdvance(c, 17)
	if c.Player.IsAnimationLocked(action.ActionAttack) || !slices.Equal(hits, []int{27, 53, 143, start + 45}) || particles != 5 {
		t.Fatalf("swap at %d, hits %v, particles %v", start, hits, particles)
	}
}

func TestSkillParticlesOnFirstTargetOnly(t *testing.T) {
	for _, tc := range []struct {
		key             keys.Char
		cons, hold, hit int
		ele             attributes.Element
	}{
		{keys.Anastasya, 0, 0, 21, attributes.Cryo},
		{keys.Anastasya, 0, 1, 49, attributes.Cryo},
		{keys.Danica, 0, 0, 27, attributes.Electro},
		{keys.Danica, 2, 0, 45, attributes.Electro},
		{keys.Mitya, 0, 0, 27, attributes.Electro},
		{keys.Mitya, 0, 1, 42, attributes.Electro},
	} {
		t.Run(tc.key.String(), func(t *testing.T) {
			c, _, ch := enhancedCore(t, tc.cons, nil, tc.key)
			c.Combat.AddEnemy(enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 1, R: 1}}))
			var particles []character.Particle
			c.Events.Subscribe(event.OnParticleReceived, func(args ...any) { particles = append(particles, args[0].(character.Particle)) }, "skill-particles")
			ch.Skill(map[string]int{"hold": tc.hold, "particle_delay": 3})
			enhancedAdvance(c, tc.hit+2)
			if len(particles) != 0 {
				t.Fatalf("early particles %v", particles)
			}
			enhancedAdvance(c, 1)
			if len(particles) != 1 || particles[0].Num != 5 || particles[0].Ele != tc.ele {
				t.Fatalf("particles at %d: %v", c.F, particles)
			}
		})
	}
}

func TestVideoCooldownStartOffsets(t *testing.T) {
	for _, tc := range []struct {
		key                keys.Char
		hold, skill, burst int
	}{
		{keys.Anastasya, 0, 916, 1082},
		{keys.Anastasya, 1, 916, 1080},
		{keys.Danica, 0, 1103, 1078},
		{keys.Mitya, 0, 1106, 903},
		{keys.Vesna, 0, 1108, 903},
		{keys.Vodyanitsa, 0, 995, 901},
	} {
		t.Run(tc.key.String(), func(t *testing.T) {
			c, _, ch := enhancedCore(t, 0, nil, tc.key)
			if _, err := ch.Skill(map[string]int{"hold": tc.hold}); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 65)
			if _, err := ch.Burst(nil); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 5)
			for _, check := range []struct {
				a     action.Action
				frame int
			}{{action.ActionBurst, 65 + tc.burst}, {action.ActionSkill, tc.skill}} {
				// Cooldowns can overlap. Check both expiry frames before
				// either one has finished, independent of special recasts.
				if got := ch.Cooldown(check.a) + c.F; got != check.frame {
					t.Errorf("%v expires at %d, want %d", check.a, got, check.frame)
				}
			}
		})
	}
}
