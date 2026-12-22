package ifa

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
)

// Flight retains the ordinary jump timing until an independent recording is available.
// The existing flight drain keeps running. An observed extra cost can be supplied per jump.
func (c *char) Jump(p map[string]int) (action.Info, error) {
	move, err := c.Character.Jump(p)
	if err == nil && c.nightsoulState.HasBlessing() && p["nightsoul_cost"] > 0 {
		c.reduceNightsoulPoints(float64(p["nightsoul_cost"]))
	}
	return move, err
}
