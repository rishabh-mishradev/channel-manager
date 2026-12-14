import os,sys
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
import p0_amal, snap_engine
def test_all():
    o=p0_amal.song_outputs()
    assert o['long']['aspect']=='16:9' and o['teaser']['aspect']=='9:16'
    assert o['long']['platform']!=o['teaser']['platform']
    st={'noveltyLedger':[]}
    assert p0_amal.novelty_record(st,'snap',script='a')['ok']
    assert not p0_amal.novelty_check(st,'snap',script='a')['ok']
    assert p0_amal.novelty_check(st,'ramtech',script='a')['ok']  # channel alag
    rows=[{'channel':'snap'},{'channel':'ramtech'}]
    assert len(p0_amal.isolated_rows(rows,'snap'))==1
    assert p0_amal.schedule_of({'scheduleDate':'2026-12-16'})['date']=='2026-12-16'
    assert p0_amal.visual_allowed('snap','bakchodi','2d')
    assert not p0_amal.visual_allowed('snap','shayari','2d')
    lim=snap_engine.nightly_limits({})
    assert lim['total']==7 and lim['per_channel']=={'snap':3,'editing':2,'ramtech':2},lim
    plan=snap_engine.pick_plan([],seed='x',kind='shayari')
    assert plan['visual_mode']!='2d'
    print('p0-amal PASS')
if __name__=='__main__': test_all()
