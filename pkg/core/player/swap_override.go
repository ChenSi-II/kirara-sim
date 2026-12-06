package player

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

// SwapController optionally constrains a party slot or replaces a click on it
// with an action by the active character. Checks must not mutate combat state.
// This is used by Anastasya's Sealing and three-stage release Skill.
type SwapController interface {
	CheckSwap(keys.Char) error
	OverridesSwap(keys.Char) bool
	ExecuteSwapOverride(keys.Char) (action.Info, error)
}

func (h *Handler) checkSwap(to keys.Char) error {
	for _, ch := range h.chars {
		if v, ok := ch.Character.(SwapController); ok {
			if err := v.CheckSwap(to); err != nil {
				return err
			}
		}
	}
	return nil
}
func (h *Handler) swapController(to keys.Char) SwapController {
	for _, ch := range h.chars {
		if v, ok := ch.Character.(SwapController); ok && v.OverridesSwap(to) {
			return v
		}
	}
	return nil
}
