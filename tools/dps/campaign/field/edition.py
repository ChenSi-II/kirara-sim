"""The seven on-field carries and the separate 7.3.52 Qixuan cohort."""
import os

MAIN=('sandrone','odette','vesna','mitya','anastasya','cyno','wriothesley')
YANG=frozenset(('ganyu','hutao','xiao','keqing','chongyun','yanfei'))
YIN=frozenset(('shenhe','qingping','xianyun','yelan'))
BOTH=frozenset(('pingmo','zhongli'))
LIYUE=('ganyu','hutao','xiao','keqing','yanfei','chongyun',
       'qingping','pingmo','zhongli','shenhe','yelan','xianyun')
GUESTS=('kamisatoayaka','danica')
EXPERIMENTS=LIYUE+GUESTS
COHORTS={'field':MAIN,'liyue':LIYUE,'guests':GUESTS,'expanded':EXPERIMENTS}
COHORT=os.getenv('FIELD_GROUP','field')
if COHORT not in COHORTS:
    raise ValueError('unknown driver cohort')
GROUP='field' if COHORT=='field' else 'liyue'
QIXUAN=GROUP=='liyue'
DRIVERS=COHORTS[COHORT]
VERSION='liyue-7352-01' if QIXUAN else 'field-120-01'
PREFIX='kirara-120-'+GROUP+'-'
NAMES=dict(zip(MAIN+EXPERIMENTS,('桑多涅','奥黛塔','薇丝纳','米提亚','安娜','赛诺','莱欧斯利',
           '甘雨','胡桃','魈','刻晴','烟绯','重云','青枰','萍末','钟离','申鹤','夜兰','闲云','神里绫华','达妮卡')))
FREE_DRIVERS=frozenset(('keqing','chongyun','yanfei','qingping'))


def prices(driver):
    """Exact, attainable team spends, including zero with an all-free team."""
    from ..live.rules import FIRST_FREE
    free=int(driver in FREE_DRIVERS)
    return range(1-free,49-7*free-int(driver in FIRST_FREE))


def driver_prices():
    return {(k,g) for k in DRIVERS for g in prices(k)}


def schedule(team):
    """Keep both ends, including 0. Eligibility never depends on measured DPS."""
    lo,hi=team['low'],team['high']
    if team.get('milestones'):
        return sorted({g for g in (lo,4,8,12,24,hi) if lo<=g<=hi})
    return list(range(lo,hi+1))


def rite(names):
    ids=set(names)
    return len(ids.intersection(LIYUE))>=2 and bool(ids & (YANG|BOTH)) and bool(ids & (YIN|BOTH))


def attacks(m):
    return m['charges']+m['normals']+(m.get('aims',0)+m.get('plungeInputs',0) if QIXUAN else 0)


def driver_test(members):
    lead,*others=members
    return QIXUAN or all(lead['damage']>=x['damage'] for x in others)
