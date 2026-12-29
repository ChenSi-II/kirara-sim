package anastasya

import (
	"encoding/json"
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/avatar"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/testhelper"
	"math"
	"os"
	"sync"
	"testing"
)

type ally struct{ *tmpl.Character }

func (*ally) Init() error { return nil }

var registerOnce sync.Once

func setup(t *testing.T, cons int) (*core.Core, *char, map[string][]info.AttackInfo) {
	t.Helper()
	registerOnce.Do(func() {
		testhelper.RegisterTestWeapon()
		for _, k := range []keys.Char{keys.Albedo, keys.Jean, keys.Fischl} {
			core.RegisterCharFunc(k, func(s *core.Core, w *character.CharWrapper, _ info.CharacterProfile) error {
				w.Character = &ally{tmpl.NewWithWrapper(s, w)}
				return nil
			})
		}
	})
	c, err := core.New(core.Opt{Seed: 1})
	if err != nil {
		t.Fatal(err)
	}
	c.Combat.SetPlayer(avatar.New(c, info.Point{}, 1))
	e := enemy.New(c, info.EnemyProfile{Level: 90, Resist: map[attributes.Element]float64{}, Pos: info.Coord{R: 1}})
	c.Combat.AddEnemy(e)
	for _, k := range []keys.Char{keys.Anastasya, keys.Albedo, keys.Jean, keys.Fischl} {
		p := testhelper.DefaultProfile(k, testhelper.TestWeaponKey)
		p.Base.Ascension = 6
		if k == keys.Anastasya {
			p.Base.Cons = cons
		}
		if _, err = c.AddChar(p); err != nil {
			t.Fatal(err)
		}
	}
	c.Player.SetActive(0)
	if err = c.Init(); err != nil {
		t.Fatal(err)
	}
	c.Combat.DefaultTarget = e.Key()
	hits := map[string][]info.AttackInfo{}
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex == 0 {
			hits[a.Info.Abil] = append(hits[a.Info.Abil], a.Info)
		}
	}, "record")
	return c, c.Player.ByIndex(0).Character.(*char), hits
}
func tick(t *testing.T, c *core.Core, n int) {
	t.Helper()
	for range n {
		c.F++
		if err := c.Tick(); err != nil {
			t.Fatal(err)
		}
	}
}
func TestNanokaAllTalentLevels(t *testing.T) {
	b, err := os.ReadFile("../../../character_imports/7.2.54/anastasya.json")
	if err != nil {
		t.Fatal(err)
	}
	var d struct {
		Skills []struct {
			Promote map[string]struct {
				Param []float64 `json:"param"`
			} `json:"promote"`
		} `json:"skills"`
	}
	if err = json.Unmarshal(b, &d); err != nil {
		t.Fatal(err)
	}
	for s, table := range [][15][30]float64{normalParams, skillParams, burstParams} {
		for lv := range 15 {
			key := []string{"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14"}[lv]
			for j, want := range d.Skills[s].Promote[key].Param {
				if table[lv][j] != want {
					t.Fatalf("skill%d lv%d param%d", s, lv, j)
				}
			}
		}
	}
}
func TestGlorySealActualSwapAndThreeStageRelease(t *testing.T) {
	c, ch, hits := setup(t, 0)
	if err := c.Player.Exec(action.ActionSkill, keys.Anastasya, map[string]int{"hold": 1}); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 61)
	if err := c.Player.Exec(action.ActionBurst, keys.Anastasya, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 110)
	if err := c.Player.ReadyCheck(action.ActionSwap, keys.Albedo, nil); err != player.ErrActionNotReady {
		t.Fatalf("sealed ready check: %v", err)
	}
	if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != player.ErrActionNotReady {
		t.Fatalf("forced sealed swap: %v", err)
	}
	remaining := ch.blessingRemaining
	for range 5 {
		if err := c.Player.Exec(action.ActionAttack, keys.Anastasya, nil); err != nil {
			t.Fatal(err)
		}
		for c.Player.IsAnimationLocked(action.ActionAttack) {
			tick(t, c, 1)
		}
	}
	if ch.blessingRemaining != remaining {
		t.Fatal("Glory timer progressed while paused")
	}
	for i, k := range []keys.Char{keys.Albedo, keys.Jean, keys.Fischl} {
		if err := c.Player.ReadyCheck(action.ActionSwap, k, nil); err != nil {
			t.Fatal(err)
		}
		if err := c.Player.Exec(action.ActionSwap, k, nil); err != nil {
			t.Fatal(err)
		}
		if c.Player.Active() != 0 {
			t.Fatal("release click swapped character")
		}
		tick(t, c, []int{45, 46, 107}[i])
	}
	if len(hits["Annihilation 1 Cryo"]) != 5 || len(hits["Annihilation 1 Stellar"]) != 1 || len(hits["Annihilation 2 Stellar"]) != 1 || len(hits["Annihilation 3 Stellar"]) != 1 {
		t.Fatalf("wrong three-stage hits: %+v", hits)
	}
	if ch.paused {
		t.Fatal("third stage did not resume blessing")
	}
	for _, a := range hits["Annihilation 1 Cryo"] {
		if a.AttackTag != attacks.AttackTagElementalArt || a.Element != attributes.Cryo || !a.IgnoreInfusion {
			t.Fatal("first-stage slashes have wrong classification")
		}
		if a.ICDTag != attacks.ICDTagAnastasyaAnnihilation {
			t.Fatal("first-stage slashes should count separately from Polestar Judgment")
		}
	}
	if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 13)
	if c.Player.Active() != 1 {
		t.Fatal("normal swap not restored")
	}
}
func TestReleaseSkillInputsAndSwirlConversion(t *testing.T) {
	c, ch, hits := setup(t, 0)
	ch.glory = true
	ch.burstGlory = true
	ch.paused = true
	ch.blessingRemaining = 900
	ch.burstUntil = 942
	ch.releaseUntil[1] = 942
	ch.AddStatus(tmpl.DiffusionRadianceKey, 480, true)
	for range 3 {
		if err := c.Player.Exec(action.ActionSkill, keys.Anastasya, nil); err != nil {
			t.Fatal(err)
		}
		tick(t, c, 91)
	}
	for _, name := range []string{"Annihilation 1 Stellar", "Annihilation 2 Stellar", "Annihilation 3 Stellar"} {
		if len(hits[name]) != 1 || hits[name][0].AttackTag != attacks.AttackTagDirectStellarSwirl {
			t.Fatalf("%s did not convert: %+v", name, hits[name])
		}
	}
	if ch.paused {
		t.Fatal("skill chain failed to resume")
	}
}
func TestMercySealingDamageReductionAndTriumph(t *testing.T) {
	c, ch, hits := setup(t, 0)
	ch.Skill(nil)
	ch.Burst(nil)
	if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 100)
	if ch.sealedUntil[0] <= c.F {
		t.Fatal("Mercy did not seal Anastasya on exit")
	}
	before := ch.sealedUntil[0]
	a := &info.AttackEvent{Info: info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarConduct}}
	c.Events.Emit(event.OnEnemyDamage, nil, a, 1.0)
	if ch.sealedUntil[0] != before-ch.sealReduction {
		t.Fatal("stellar damage did not shorten seal")
	}
	c.Events.Emit(event.OnEnemyDamage, nil, a, 1.0)
	if ch.sealedUntil[0] != before-ch.sealReduction {
		t.Fatal("same-frame multi-target shortened twice")
	}
	ch.sealedUntil[0] = c.F + 1
	tick(t, c, 1)
	if err := c.Player.Exec(action.ActionSwap, keys.Anastasya, nil); err != nil {
		t.Fatal(err)
	}
	tick(t, c, 100)
	if len(hits["Stellar Edict Triumph"]) != 1 || c.Player.Active() != 0 || ch.paused {
		t.Fatal("Mercy release failed")
	}
}

func TestDelayedMercySwapStartsFullSealWithoutExtendingBurst(t *testing.T) {
	c, ch, _ := setup(t, 0)
	reduction := ch.sealReduction
	ch.sealReduction = 0 // Isolate the two natural timers from the crown's stellar hits.
	ch.Skill(nil)
	ch.Burst(nil)
	expiry := ch.burstUntil
	tick(t, c, 360)
	if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != nil {
		t.Fatal(err)
	}
	// Count from the actual character switch (including any configured swap delay).
	for c.Player.Active() == ch.Index() && c.F < 420 {
		tick(t, c, 1)
	}
	start := c.F
	if c.Player.Active() == ch.Index() || ch.sealedUntil[ch.Index()] != start+1089 {
		t.Fatalf("Mercy swap at %d: seal expiry = %d", start, ch.sealedUntil[ch.Index()])
	}
	tick(t, c, expiry-c.F)
	if ch.paused || ch.CheckSwap(keys.Anastasya) != player.ErrActionNotReady {
		t.Fatal("crown timer should resume at burst expiry while the later seal is still active")
	}
	damage := &info.AttackEvent{Info: info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarConduct}}
	ch.sealReduction = reduction
	until := ch.sealedUntil[ch.Index()]
	c.Events.Emit(event.OnEnemyDamage, nil, damage, 1.0)
	if ch.sealedUntil[ch.Index()] != until-ch.sealReduction {
		t.Fatal("stellar damage should still shorten the active seal after burst expiry")
	}
}

func TestHonorSharingAndConstellations(t *testing.T) {
	for _, cons := range []int{0, 1, 4} {
		c, ch, _ := setup(t, cons)
		ch.honorUntil = 1200
		ch.seal(0, 100)
		want := 1.0 + 1.0/3
		if cons >= 1 {
			want = 2
		}
		if math.Abs(ch.honorUnits(1)-want) > 1e-9 {
			t.Fatalf("C%d units %v want %v", cons, ch.honorUnits(1), want)
		}
		donor := 0.0
		if cons >= 1 {
			donor = 1
		}
		if ch.honorUnits(0) != donor {
			t.Fatal("donor retention")
		}
		tick(t, c, 581)
		if ch.honorUnits(1) != 1 {
			t.Fatal("shared honor did not expire eight seconds after unseal")
		}
	}
}

func TestC6GloryThirdStageAndMercySwapProc(t *testing.T) {
	for _, hold := range []int{0, 1} {
		c, ch, hits := setup(t, 6)
		ch.Skill(map[string]int{"hold": hold})
		tick(t, c, 61)
		if hold == 1 {
			ch.Skill(nil)
			tick(t, c, 81)
			if len(hits["Annihilation C6"]) != 1 {
				t.Fatal("Glory C6 missing")
			}
			want := burstParams[ch.TalentLvlBurst()][13] * 2.5 * 1.3
			if math.Abs(hits["Annihilation C6"][0].Mult-want) > 1e-9 {
				t.Fatal("C6/C2 third-stage multipliers")
			}
			if ch.c6Glory {
				t.Fatal("Glory C6 proc not consumed")
			}
		} else {
			if err := c.Player.Exec(action.ActionSwap, keys.Albedo, nil); err != nil {
				t.Fatal(err)
			}
			tick(t, c, 100)
			if len(hits["Stellar Edict Triumph"]) != 1 || ch.c6Mercy {
				t.Fatal("Mercy C6 swap proc missing/not consumed")
			}
		}
	}
}
func TestGloryNormalsShortenSealOnInput(t *testing.T) {
	c, ch, _ := setup(t, 0)
	ch.Skill(map[string]int{"hold": 1})
	ch.Burst(nil)
	before := ch.sealedUntil[1]
	ch.Attack(nil)
	if ch.sealedUntil[1] != before-117 {
		t.Fatal("Glory normal input did not shorten seal")
	}
	c.F += 6
	ch.Attack(nil)
	if ch.sealedUntil[1] != before-117-228 {
		t.Fatal("next normal did not shorten seal")
	}
}

func TestC2C4HonorAndTeamStarBonuses(t *testing.T) {
	c, ch, _ := setup(t, 4)
	self := c.Player.ByIndex(0)
	baseCD := self.Stat(attributes.CD)
	baseATK := self.Stat(attributes.ATKP)
	ch.Skill(nil)
	if math.Abs(self.Stat(attributes.CD)-baseCD-.12*1.3) > 1e-9 || math.Abs(self.Stat(attributes.ATKP)-baseATK-.15*1.3) > 1e-9 {
		t.Fatal("C4 did not amplify all C1 honor stats")
	}
	a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 1, AttackTag: attacks.AttackTagDirectStellarConduct}}
	ch.Core.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
	if math.Abs(a.Info.Elevation-.05) > 1e-9 {
		t.Fatal("C2 team elevation missing")
	}
	if !c.StarReactions.EnhancedVortex || c.StarReactions.DiffusionBaseMultiplier != 1.1 || !c.StarReactions.PrismImmediateSettlement {
		t.Fatal("A4 reaction modifiers missing")
	}
}
