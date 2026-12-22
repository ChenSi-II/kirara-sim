// Nanoka equipment and character registration.
package silverdawn

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

func init() { core.RegisterWeaponFunc(keys.Silverdawn, NewWeapon) }
