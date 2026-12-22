"""Build a separate, local-only diagnostic benchmark with three experimental switches.

Run from the repository root. Go's build overlay leaves simulator sources and
the production binary untouched. One request at a time, matching dpsbench.
Only Yanfei receives modified stats. Changing a return amount leaves status
keys, charge accounting, expiry, application and ICD checks in place.
"""
import argparse
import hashlib
import json
from pathlib import Path
from textwrap import dedent


MODS = 'pkg/core/player/character/mods.go'
PINGMO = 'internal/characters/pingmo/pingmo.go'
MAIN = 'cmd/dpsbench/main.go'


def patches():
    yield MODS, [
        ('"github.com/genshinsim/gcsim/pkg/core/info"',
         '"github.com/genshinsim/gcsim/pkg/core/info"\n\t"github.com/genshinsim/gcsim/pkg/core/keys"'),
        ('func (c *CharWrapper) AddStatMod(mod StatMod) {', dedent("""
            // Diagnostic binary only, zero means normal gameplay.
            var StudyOmit uint8

            func (c *CharWrapper) OmitForYanfei(group uint8) bool {
                return StudyOmit&group != 0 && c.Base.Key == keys.Yanfei
            }

            func (c *CharWrapper) AddStatMod(mod StatMod) {
                var mask uint8
                switch mod.Key() {
                case "pingmo-major", "pingmo-a4", "pingmo-c6":
                    mask = 1
                case "grace-of-kenosis", "guidance-of-theosis", "nicole-c2":
                    mask = 4
                }
                if c.OmitForYanfei(mask) {
                    original := mod.Amount
                    mod.Amount = func() []float64 {
                        original()
                        return nil
                    }
                }
        """).strip()),
        ('func (c *CharWrapper) AddAttackMod(mod AttackMod) {', dedent("""
            func (c *CharWrapper) AddAttackMod(mod AttackMod) {
                if mod.Key() == "yelan-a4" && c.OmitForYanfei(2) {
                    original := mod.Amount
                    mod.Amount = func(a *info.AttackEvent, t info.Target) []float64 {
                        original(a, t)
                        return nil
                    }
                }
        """).strip()),
    ]
    yield PINGMO, [
        ('a.Info.FlatDmg += mult * min(capATK, c.TotalAtk())', dedent("""
            flat := mult * min(capATK, c.TotalAtk())
            if !m.OmitForYanfei(1) {
                a.Info.FlatDmg += flat
            }
        """).strip()),
    ]
    yield MAIN, [
        ('"bufio"', '"bufio"\n\t"crypto/sha256"\n\t"github.com/genshinsim/gcsim/pkg/core/player/character"'),
        ('type request struct {', 'type request struct {\n\tOmit uint8 `json:"omit"`'),
        ('type result struct {', 'type result struct {\n\tSequence string `json:"sequence"`\n\tOmit uint8 `json:"omit"`'),
        ('func trial(q request) (out *result, err error) {', dedent("""
            func trial(q request) (out *result, err error) {
                if q.Omit > 7 {
                    return nil, errors.New("invalid experimental condition")
                }
                character.StudyOmit = q.Omit
                defer func() { character.StudyOmit = 0 }()
                journal := sha256.New()
                track := json.NewEncoder(journal)
        """).strip()),
        ('for _, a := range ch.ActionEvents {', dedent("""
            if err := track.Encode(schedule{Inputs: ch.ActionEvents, Blocked: ch.FailedActions}); err != nil {
                return nil, err
            }
            for _, a := range ch.ActionEvents {
        """).strip()),
        ('if q.N > 1 {', dedent("""
            out.Omit = q.Omit
            out.Sequence = fmt.Sprintf("%x", journal.Sum(nil))
            if q.N > 1 {
        """).strip()),
    ]


def make(root, dest):
    dest.mkdir(exist_ok=False, parents=True)
    targets = {}
    hashes = {}
    for rel, edits in patches():
        path = (root / rel).resolve(strict=True)
        data = path.read_text(encoding='utf-8')
        hashes[rel] = hashlib.sha256(data.encode()).hexdigest()
        for before, after in edits:
            if data.count(before) != 1:
                raise ValueError(f"source changed at {rel} {before}")
            data = data.replace(before, after)
        output = dest / path.name
        with output.open('x', encoding='utf-8', newline='\n') as fh:
            fh.write(data)
        targets[str(path)] = str(output.resolve())
    (dest / 'hashes.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    (dest / 'overlay.json').write_text(json.dumps({'Replace': targets}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest', type=Path)
    make(Path.cwd(), parser.parse_args().dest)
