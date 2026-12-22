// Nanoka equipment and character registration.
package epochaladvent

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

func init() { core.RegisterSetFunc(keys.EpochalAdvent, NewSet) }
