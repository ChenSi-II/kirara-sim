package seedofdeceit

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/gadget"
)

const WindowKey = "nefer-seed-of-deceit-window"

type Seed struct{ *gadget.Gadget }

func New(c *core.Core, pos info.Point) *Seed {
	s := &Seed{gadget.New(c, pos, 0.2, info.GadgetTypSeedOfDeceit)}
	// The available description gives no independent lifetime for converted seeds.
	s.Duration = -1
	return s
}
func (s *Seed) HandleAttack(*info.AttackEvent) float64 { return 0 }
