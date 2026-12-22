package kachina

import (
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/internal/template/nightsoul"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

type char struct {
	*tmpl.Character
	twirlySrc int
	mounted   bool
	twirlyPos info.Point
	ns        *nightsoul.State
	slamCost  float64
}

func NewChar(s *core.Core, w *character.CharWrapper, p info.CharacterProfile) error {
	c := &char{Character: tmpl.NewWithWrapper(s, w)}
	c.ns = nightsoul.New(s, w)
	c.ns.MaxPoints = 60
	c.slamCost = 10 // Reproduces six independent slams for a full 60-point cast.
	if n := p.Params["slam_cost"]; n > 0 {
		c.slamCost = float64(n)
	}
	c.EnergyMax = 70
	c.NormalHitNum = 4
	c.SkillCon = 3
	c.BurstCon = 5
	w.Character = c
	return nil
}

func (c *char) Init() error {
	c.Core.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		if args[0].(int) == c.Index() && c.mounted {
			c.twirlyPos = c.Core.Combat.Player().Pos()
			c.mounted = false
			c.pickupShards()
		}
	}, "kachina-dismount")
	c.initAscensions()
	c.initConstellations()
	return nil
}
