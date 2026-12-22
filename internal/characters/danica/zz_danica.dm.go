// Nanoka equipment and character registration.
package danica

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

func init() { core.RegisterCharFunc(keys.Danica, NewChar) }
