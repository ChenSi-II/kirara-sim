package character

import "github.com/genshinsim/gcsim/pkg/core/action"

// LockSwapSkill starts an automatic entry skill at the actual switch, after
// the swap animation has finished ticking. Its hitmarks already use this frame.
func (c *Character) LockSwapSkill(a action.Info) {
	c.Core.Tasks.Add(func() {
		if c.Core.Player.Active() == c.Index() {
			a.FramePausedOnHitlag = c.FramePausedOnHitlag
			c.Core.Player.SetActionUsed(c.Index(), action.ActionSkill, &a)
		}
	}, 0)
}
