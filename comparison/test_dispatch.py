"""ZBOX integration tests. Requires the completed 40-row flight library."""
import numpy as np
from comparison import vehicles as v

def test_no_access():
    assert v.dispatch('joint_light',np.full(40,5000.),np.zeros(40,bool))[:2]==([],[])

def test_battery_and_capability():
    yes=np.ones(40,bool)
    score=np.arange(40,dtype=float)+1000
    assert not v.dispatch('drone_standard',score,yes)[1]
    assert not v.dispatch('drone_light',score,yes,tool_wh=25)[1]
    assert not v.dispatch('ugv',score,yes,capacity=60)[0]
    near=np.arange(40)<7
    assert len(v.dispatch('ugv',score,near)[0])==7
    assert len(v.dispatch('ugv',score,near,capacity=384)[0])==6
    assert len(v.dispatch('ugv',score,np.arange(40)>=33)[0])==6

def test_single_row_and_flight_failure(monkeypatch):
    score=np.full(40,1000.)
    one=np.arange(40)==19
    gr,ar,*_=v.dispatch('joint_light',score,one)
    assert gr+ar==[20]
    monkeypatch.setattr(v,'valid',np.zeros(40,bool))
    assert not v.dispatch('drone_light',score,one)[1]

def test_night_limit(monkeypatch):
    from dataclasses import replace
    monkeypatch.setattr(v,'rig',replace(v.rig,night_min=24))
    assert not v.dispatch('ugv',np.full(40,1000.),np.ones(40,bool))[0]
