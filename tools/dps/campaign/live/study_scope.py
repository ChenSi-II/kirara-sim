"""Bind optional control packs to the exact published cohort."""
from hashlib import sha256
from ..model import require


def selected(teams, allowed):
    by_key = {t.key:t for t in allowed}
    if teams is None:
        return list(allowed)
    keys = teams.split(',')
    require(bool(keys) and len(set(keys))==len(keys) and set(keys)<=by_key.keys(),
            'unknown or duplicate study team')
    return [by_key[k] for k in keys]


def index_path(public, name, requested, allowed):
    keys=sorted(t.key for t in requested)
    require(keys and len(keys)==len(set(keys)) and set(keys)<={t.key for t in allowed},
            'invalid study scope')
    if len(keys)==len(allowed):
        return public/name
    signature=sha256(','.join(keys).encode()).hexdigest()[:12]
    return public/(name.removesuffix('.js')+'-'+signature+'.js')


def tick(folder, team, gold, kind, samples=None):
    """Write a counter next to a new point. Reused samples and audits stay out."""
    from .duet_search import stamp, work_at
    if team.names[0]!='yanfei' or 'nicole' not in team.names:
        return
    require(kind in ('marginal','quest','technique') and
            (samples is None or isinstance(samples,int) and samples>=0),'invalid diagnostic counter')
    stamp(work_at(folder,team.key,gold), team.key,gold,
          kind if samples is None else 'done',int(samples is not None),1,0,0,samples or 0)
