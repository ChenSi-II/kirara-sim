package characters

import (
	"fmt"
	"slices"
	"testing"

	_ "github.com/genshinsim/gcsim/internal/characters/alyosha"
	_ "github.com/genshinsim/gcsim/internal/characters/iansan"
	_ "github.com/genshinsim/gcsim/internal/characters/ifa"
	_ "github.com/genshinsim/gcsim/internal/characters/illuga"
	_ "github.com/genshinsim/gcsim/internal/characters/jahoda"
	_ "github.com/genshinsim/gcsim/internal/characters/kachina"
	_ "github.com/genshinsim/gcsim/internal/characters/lohen"
	_ "github.com/genshinsim/gcsim/internal/characters/nefer"
	_ "github.com/genshinsim/gcsim/internal/characters/odette"
	_ "github.com/genshinsim/gcsim/internal/characters/prune"
	_ "github.com/genshinsim/gcsim/internal/characters/sandrone"
	_ "github.com/genshinsim/gcsim/internal/characters/zibai"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/testhelper"
)

func TestOdetteAndAlyoshaFrameTables(t *testing.T) {
	for _, tc := range []struct {
		key                  keys.Char
		hits                 [][]int
		next                 []int
		caHit, caSwap, caEnd int
		xingqiuDelay         int
	}{
		{keys.Odette, [][]int{{9}, {9}, {16, 31}, {15}, {15}}, []int{17, 19, 54, 53, 62}, 30, 30, 83, 12},
		{keys.Alyosha, [][]int{{13}, {14}, {17, 32}, {17}}, []int{18, 23, 53, 56}, 24, 61, 63, 14},
	} {
		for _, mode := range []int{0, 1} {
			t.Run(fmt.Sprintf("%s/community=%d", tc.key, mode), func(t *testing.T) {
				c, targets := makeCore(1)
				profile := testhelper.DefaultProfile(tc.key, testhelper.TestWeaponKey)
				profile.Params = map[string]int{"community_frames": mode}
				idx, err := c.AddChar(profile)
				if err != nil {
					t.Fatal(err)
				}
				if err := c.Init(); err != nil {
					t.Fatal(err)
				}
				c.Combat.DefaultTarget = targets[0].Key()
				ch := c.Player.ByIndex(idx)
				if delay := ch.AnimationStartDelay(info.AnimationXingqiuN0StartDelay); delay != tc.xingqiuDelay {
					t.Fatalf("Xingqiu first normal trigger delay = %d, want %d", delay, tc.xingqiuDelay)
				}
				var hits []int
				start := c.F
				c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
					atk := args[1].(*info.AttackEvent).Info
					if atk.ActorIndex == idx && (atk.AttackTag == attacks.AttackTagNormal || atk.AttackTag == attacks.AttackTagExtra || atk.AttackTag == attacks.AttackTagElementalArt) {
						hits = append(hits, c.F-start)
					}
				}, "test-frame-table")
				checkHits := func(elapsed int, want []int) {
					t.Helper()
					for c.F < start+elapsed {
						advanceCoreFrame(c)
					}
					if !slices.Equal(hits, want) {
						t.Fatalf("hit frames %v, want %v", hits, want)
					}
					start, hits = c.F, nil
				}
				for i, want := range tc.hits {
					a, err := ch.Attack(nil)
					if err != nil {
						t.Fatal(err)
					}
					if a.Frames(action.ActionAttack) != tc.next[i] || a.CanQueueAfter != want[len(want)-1] {
						t.Fatalf("N%d next normal at %d, queue at %d", i+1, a.Frames(action.ActionAttack), a.CanQueueAfter)
					}
					checkHits(tc.next[i], want)
				}
				a, err := ch.ChargeAttack(nil)
				if err != nil {
					t.Fatal(err)
				}
				if a.CanQueueAfter != tc.caHit || a.Frames(action.ActionSwap) != tc.caSwap || a.AnimationLength != tc.caEnd {
					t.Fatalf("charged attack queue/swap/end = %d/%d/%d", a.CanQueueAfter, a.Frames(action.ActionSwap), a.AnimationLength)
				}
				checkHits(tc.caEnd, []int{tc.caHit})
				if tc.key == keys.Alyosha {
					e, err := ch.Skill(map[string]int{"hold": 1})
					if err != nil {
						t.Fatal(err)
					}
					if e.CanQueueAfter != 137 || e.Frames(action.ActionSwap) != 137 || e.Frames(action.ActionBurst) != 138 || e.AnimationLength != 142 {
						t.Fatalf("hold E queue/swap/Q/end = %d/%d/%d/%d", e.CanQueueAfter, e.Frames(action.ActionSwap), e.Frames(action.ActionBurst), e.AnimationLength)
					}
					checkHits(142, []int{113})
					if got := ch.Cooldown(action.ActionSkill); got != 15*60+111-142 {
						t.Fatalf("hold E cooldown after 142 frames = %d", got)
					}
				}
			})
		}
	}
}

func TestCommunityCharactersRuntime(t *testing.T) {
	characters := []keys.Char{
		keys.Alyosha, keys.Iansan, keys.Ifa, keys.Illuga, keys.Jahoda, keys.Kachina,
		keys.Lohen, keys.Nefer, keys.Odette, keys.Prune, keys.Sandrone, keys.Zibai,
	}
	for _, key := range characters {
		t.Run(key.String(), func(t *testing.T) {
			c, targets := makeCore(1)
			profile := testhelper.DefaultProfile(key, testhelper.TestWeaponKey)
			profile.Base.Cons = 6
			profile.Base.Ascension = 6
			idx, err := c.AddChar(profile)
			if err != nil {
				t.Fatalf("add character: %v", err)
			}
			c.Player.SetActive(idx)
			if err := c.Init(); err != nil {
				t.Fatalf("initialize core: %v", err)
			}
			c.Combat.DefaultTarget = targets[0].Key()

			hits := 0
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				if args[1].(*info.AttackEvent).Info.ActorIndex == idx {
					hits++
				}
			}, "community-runtime-hits")

			if err := c.Player.Exec(action.ActionAttack, key, nil); err != nil {
				t.Fatalf("attack: %v", err)
			}
			for range 90 {
				advanceCoreFrame(c)
			}
			if err := c.Player.Exec(action.ActionSkill, key, nil); err != nil {
				t.Fatalf("skill: %v", err)
			}
			for range 420 {
				advanceCoreFrame(c)
			}
			c.Player.Chars()[idx].AddEnergy("community-runtime", 1000)
			if err := c.Player.Exec(action.ActionBurst, key, nil); err != nil {
				t.Fatalf("burst: %v", err)
			}
			for range 240 {
				advanceCoreFrame(c)
			}
			if hits == 0 {
				t.Error("expected at least one character damage event")
			}
		})
	}
}

func TestCommunityTransformationActions(t *testing.T) {
	tests := []struct {
		key    keys.Char
		setup  func(int)
		wait   int
		action action.Action
	}{
		{key: keys.Ifa, wait: 45, action: action.ActionAttack},
		{key: keys.Nefer, setup: func(_ int) {}, wait: 45, action: action.ActionCharge},
		{key: keys.Odette, wait: 70, action: action.ActionSkill},
		{key: keys.Zibai, wait: 7 * 60, action: action.ActionSkill},
	}
	for _, tc := range tests {
		t.Run(tc.key.String(), func(t *testing.T) {
			c, targets := makeCore(1)
			profile := testhelper.DefaultProfile(tc.key, testhelper.TestWeaponKey)
			profile.Base.Cons, profile.Base.Ascension = 6, 6
			idx, err := c.AddChar(profile)
			if err != nil {
				t.Fatal(err)
			}
			c.Player.SetActive(idx)
			if err := c.Init(); err != nil {
				t.Fatal(err)
			}
			c.Combat.DefaultTarget = targets[0].Key()
			if tc.key == keys.Nefer {
				c.Player.SetVerdantDew(1)
			}
			if err := c.Player.Exec(action.ActionSkill, tc.key, nil); err != nil {
				t.Fatalf("initial skill: %v", err)
			}
			for range tc.wait {
				advanceCoreFrame(c)
			}
			if err := c.Player.Exec(tc.action, tc.key, nil); err != nil {
				t.Fatalf("transformed action: %v", err)
			}
			for range 120 {
				advanceCoreFrame(c)
			}
		})
	}
}
