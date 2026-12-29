package main

import (
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"sort"
	"strings"

	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	support "github.com/genshinsim/gcsim/pkg/result"
)

const duration = 120

// Planned covers the entire encounter. Required describes one complete rotation.
type preset struct {
	Anchor    string     `json:"anchor"`
	Required  [4]casts   `json:"required"`
	ID        string     `json:"id"`
	Keys      [4]string  `json:"keys"`
	Rotation  string     `json:"rotation"`
	Planned   [4]int     `json:"planned"`
	Reference *reference `json:"reference,omitempty"`
}

// Only fixed rotations and reference summaries cross the build boundary.
// The dashboard has no campaign runner, training input or writable catalog.
type reference struct {
	Weapons     [4]string `json:"weapons"`
	Sets        [4]string `json:"sets"`
	Cons        [4]int    `json:"cons"`
	DPS         int       `json:"dps"`
	NoDrops     int       `json:"noDrops"`
	CycleDamage int       `json:"cycleDamage"`
	CycleFrames int       `json:"cycleFrames"`
	CycleStart  int       `json:"cycleStart"`
}

//go:embed manual.json
var manual []byte

//go:embed catalog.json
var catalog []byte

func loadPresets(data []byte) []preset {
	var list []preset
	if err := json.Unmarshal(data, &list); err != nil {
		panic("invalid embedded team catalog")
	}
	return list
}

var presets = append(loadPresets(manual), loadPresets(catalog)...)

type ownership struct {
	Key      string `json:"key"`
	Level    int    `json:"level"`
	Talent   int    `json:"talent"`
	Weapon   int    `json:"weapon"`
	Equipped int    `json:"equipped"`
}

func matchPresets(box []ownership) ([]preset, error) {
	if len(box) == 0 || len(box) > 256 {
		return nil, errors.New("invalid box")
	}
	scores := map[string]int{}
	for _, c := range box {
		if _, dup := scores[c.Key]; dup || len(c.Key) > 48 || c.Level < 0 || c.Level > 100 || c.Talent < 0 || c.Talent > 15 || c.Weapon < 0 || c.Weapon > 100 || c.Equipped < 0 || c.Equipped > 5 {
			return nil, errors.New("invalid investment")
		}
		scores[c.Key] = c.Level + c.Weapon + 10*c.Talent + 20*c.Equipped
	}
	out := []preset{}
	rank := map[string]int{}
	for _, p := range presets {
		ready := true
		for _, key := range p.Keys {
			score, ok := scores[key]
			if !ok {
				ready = false
				break
			}
			rank[p.ID] += score
		}
		if ready {
			out = append(out, p)
		}
	}
	sort.SliceStable(out, func(i, j int) bool { return rank[out[i].ID] > rank[out[j].ID] })
	return out, nil
}

type build struct {
	Key         string             `json:"key"`
	Level       int                `json:"level"`
	Cap         int                `json:"cap"`
	Cons        int                `json:"cons"`
	Talents     []int              `json:"talents"`
	Weapon      string             `json:"weapon"`
	WeaponLevel int                `json:"weaponLevel"`
	WeaponCap   int                `json:"weaponCap"`
	Refine      int                `json:"refine"`
	Sets        map[string]int     `json:"sets"`
	Stats       map[string]float64 `json:"stats"`
}

var errBuild = errors.New("unsupported team build")

func configFor(p preset, team []build, stress bool, extra [4]float64) (string, error) {
	if len(team) != 4 {
		return "", errBuild
	}
	var b strings.Builder
	fmt.Fprintf(&b, "options duration=%d swap_delay=12 hitlag=true;\ntarget lvl=100 resist=0.1", duration)
	if !stress {
		b.WriteString(" particle_threshold=250000 particle_drop_count=1")
	}
	b.WriteString(";\n")
	for i, m := range team {
		name := strings.ToLower(p.Keys[i])
		key, e := keys.CharString(name)
		weapon, werr := keys.WeaponString(m.Weapon)
		if e != nil || !support.IsCharacterComplete(key) || werr != nil || weapon == 0 || m.Key != p.Keys[i] ||
			m.Level < 1 || m.Level > m.Cap || m.Cap > 100 || m.Cons < 0 || m.Cons > 6 || m.WeaponLevel < 1 || m.WeaponLevel > m.WeaponCap || m.WeaponCap > 100 || m.Refine < 1 || m.Refine > 5 || len(m.Talents) != 3 || len(m.Sets) > 2 || len(m.Stats) == 0 {
			return "", errBuild
		}
		for _, n := range m.Talents {
			if n < 1 || n > 10 {
				return "", errBuild
			}
		}
		fmt.Fprintf(&b, "%s char lvl=%d/%d cons=%d talent=%d,%d,%d;\n", name, m.Level, m.Cap, m.Cons, m.Talents[0], m.Talents[1], m.Talents[2])
		fmt.Fprintf(&b, "%s add weapon=%q refine=%d lvl=%d/%d;\n", name, weapon.String(), m.Refine, m.WeaponLevel, m.WeaponCap)
		var sets, stats []string
		count := 0
		for set, n := range m.Sets {
			k, err := keys.SetString(set)
			if err != nil || k == 0 || (n != 2 && n != 4) {
				return "", errBuild
			}
			count += n
			sets = append(sets, fmt.Sprintf("%s add set=%q count=%d;\n", name, k.String(), n))
		}
		if count > 4 {
			return "", errBuild
		}
		sort.Strings(sets)
		b.WriteString(strings.Join(sets, ""))
		for stat, v := range m.Stats {
			id := attributes.StrToStatType(stat)
			if id <= attributes.NoStat || id > attributes.PhyP || v < 0 || v > 100000 || math.IsNaN(v) {
				return "", errBuild
			}
			if stat != "er" {
				stats = append(stats, fmt.Sprintf("%s=%.6f", stat, v))
			}
		}
		stats = append(stats, fmt.Sprintf("er=%.6f", max(0, m.Stats["er"]+extra[i])))
		sort.Strings(stats)
		fmt.Fprintf(&b, "%s add stats %s;\n", name, strings.Join(stats, " "))
	}
	fmt.Fprintf(&b, "active %s;\nwhile 1 {\n%s\n}", strings.ToLower(p.Keys[0]), p.Rotation)
	return b.String(), nil
}
