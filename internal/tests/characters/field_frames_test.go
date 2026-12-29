package characters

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
)

// Run at base speed without hitlag so the raw hitmarks and the requested
// hitlag (in frames) are checked independently.
func TestFieldCynoNormalTimings(t *testing.T) {
	for _, burst := range []bool{false, true} {
		c, _, ch := enhancedCore(t, 0, nil, keys.Cyno)
		gaps := []int{15, 22, 27, 58}
		marks := []int{14, 32, 50, 59, 91}
		halts := []float64{.6, 3.6, 0, 1.2, 2.4}
		if burst {
			a, _ := ch.Burst(nil)
			if a.Frames(action.ActionAttack) != 84 || a.Frames(action.ActionSwap) != 83 {
				t.Fatal("Q cancels")
			}
			enhancedAdvance(c, 84)
			gaps = []int{16, 31, 41, 27, 62}
			marks = []int{12, 30, 65, 93, 102, 155}
			halts = []float64{.6, .6, 1.8, .6, 1.8, 3}
		}
		start := c.F
		var hits []int
		var h []float64
		c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if a.Info.AttackTag == attacks.AttackTagNormal {
				hits = append(hits, c.F-start)
				h = append(h, a.Info.HitlagHaltFrames)
			}
		}, "field-cyno")
		for i, gap := range gaps {
			a, err := ch.Attack(nil)
			if err != nil || a.Frames(action.ActionAttack) != gap {
				t.Fatalf("burst=%t N%d: gap %d, %v", burst, i+1, a.Frames(action.ActionAttack), err)
			}
			enhancedAdvance(c, gap)
		}
		if !slices.Equal(hits, marks) {
			t.Fatalf("burst=%t hitmarks %v, want %v", burst, hits, marks)
		}
		for i, v := range h {
			closeEnh(t, v, halts[i])
		}
	}
}

func TestFieldCynoNewPactAndTransfer(t *testing.T) {
	c, e, ch := enhancedCore(t, 2, nil, keys.Cyno, keys.Qiqi)
	setTestField(c, true)
	tag := info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarConduct}
	_, _ = ch.Skill(nil)
	enhancedAdvance(c, 43)
	_, _ = ch.Attack(nil)
	enhancedAdvance(c, 30)
	closeEnh(t, ch.ReactBonus(tag), .16)
	bonus := ch.Stat(attributes.ElectroP)
	_, _ = ch.Burst(nil)
	// Normal C2 stacks have their own four-second expiry. The extra stacks
	// granted by Together We Rise are limited to that instance.
	closeEnh(t, ch.Stat(attributes.ElectroP), bonus)
	closeEnh(t, ch.ReactBonus(tag), 0)
	enhancedAdvance(c, 85)
	enhancedHit(c, e, 0, attacks.AttackTagNormal)
	enhancedAdvance(c, 10)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnCharacterSwap, 0, 1)
	closeEnh(t, ch.ReactBonus(tag), 0)
	closeEnh(t, c.Player.ByIndex(1).ReactBonus(tag), .16)
}

func TestFieldWriothesleyHitmarks(t *testing.T) {
	c, _, ch := enhancedCore(t, 0, nil, keys.Wriothesley)
	skill, _ := ch.Skill(nil)
	if skill.Frames(action.ActionAttack) != 15 || skill.Frames(action.ActionBurst) != 5 || skill.Frames(action.ActionSwap) != 19 {
		t.Fatal("E cancels")
	}
	enhancedAdvance(c, 15)
	start := c.F
	var hits, burstHits []int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		switch {
		case strings.HasPrefix(a.Info.Abil, "Normal"):
			hits = append(hits, c.F-start)
			if a.Pattern.Shape.PointInShape(info.Point{X: 1.6, Y: 1}) != (len(hits) == 6) {
				t.Errorf("incorrect N%d hitbox", len(hits))
			}
		case a.Info.Abil == "Charge Attack":
			hits = append(hits, c.F-start)
		case a.Info.Abil == "Darkgold Wolfbite" || a.Info.Abil == "Surging Blade":
			burstHits = append(burstHits, c.F-start)
		}
	}, "field-wrio")
	for i, n := range []int{14, 13, 24, 41, 39} {
		a, _ := ch.Attack(nil)
		next := action.ActionAttack
		if i == 4 {
			next = action.ActionCharge
		}
		if a.Frames(next) != n {
			t.Fatalf("N%d: %d", i+1, a.Frames(next))
		}
		enhancedAdvance(c, n)
	}
	z, _ := ch.ChargeAttack(nil)
	if z.Frames(action.ActionAttack) != 52 || z.Frames(action.ActionSwap) != 49 {
		t.Fatal("charge cancels")
	}
	enhancedAdvance(c, 52)
	if !slices.Equal(hits, []int{12, 24, 45, 76, 86, 131, 150}) {
		t.Fatalf("E N5C hitmarks %v", hits)
	}
	start = c.F
	q, _ := ch.Burst(nil)
	if q.Frames(action.ActionSwap) != 94 || q.Frames(action.ActionAttack) != 133 {
		t.Fatal("burst cancels")
	}
	enhancedAdvance(c, 165)
	if !slices.Equal(burstHits, []int{99, 104, 109, 114, 119, 160}) {
		t.Fatalf("burst hitmarks %v", burstHits)
	}
}

func TestFieldWriothesleyLowHPCharge(t *testing.T) {
	c, _, ch := enhancedCore(t, 6, nil, keys.Wriothesley, keys.Qiqi)
	setTestField(c, true)
	_, _ = ch.Skill(nil)
	enhancedAdvance(c, 30)
	for range 5 {
		_, _ = ch.Attack(nil)
		enhancedAdvance(c, 50)
	}
	var hits []float64
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if strings.HasPrefix(a.Info.Abil, "Luster:") {
			hits = append(hits, a.Info.Mult)
		}
	}, "field-wrio-ca")
	// Both are Luster, not a normal enhanced by the >50% HP check.
	for _, v := range []float64{.57, .19} {
		ch.SetHPByRatio(v)
		_, _ = ch.ChargeAttack(nil)
		enhancedAdvance(c, 55)
	}
	if len(hits) != 4 {
		t.Fatalf("each charge must create its own C6 icicle: %v", hits)
	}
	closeEnh(t, hits[0], hits[2])
	closeEnh(t, hits[0]*.6, hits[1])
	closeEnh(t, hits[1], hits[3])
	if ch.StatusExpiry("wriothesley-e") != ch.StatusExpiry("wriothesley-a4") {
		t.Fatal("A4 did not follow C1 extension")
	}
	c.Player.SetActive(1)
	c.Events.Emit(event.OnCharacterSwap, 0, 1)
	if ch.StatusIsActive("wriothesley-a4") {
		t.Fatal("A4 leaked after swapping out")
	}
}
