from datetime import datetime
from types import SimpleNamespace

from click.testing import CliRunner
from fs.memoryfs import MemoryFS
from pytest import mark

from test.conftest import Environment
from tracs.activity import Activity, MultipartActivity
from tracs.cli import group
from tracs.db import ActivityDb
from tracs.group import group_activities2
from tracs.group import ungroup_activities
from tracs.pluginmgr import Registry
from tracs.rules import RuleParser

@mark.parametrize( 'names,answer,expected', [
	( [None, 'Walk', 'Ride'], 'y\n1\n', 'Ride' ),
	( [None, 'Walk', 'Walk'], 'y\n', 'Walk' ),
	( [None, None, None], 'y\n', None ),
] )
def test_group_with_missing_names( names, answer, expected ):
	db = ActivityDb( fs=MemoryFS() )
	ctx = SimpleNamespace( db=db, parser=RuleParser(), force=False, pretend=False )
	for i, name in enumerate( names, 1 ):
		db.insert( Activity( uid=f'a:{i}', name=name, starttime=datetime( 2022, 2, 22, 10, 0, i ) ) )

	result = CliRunner().invoke( group, obj=ctx, input=answer, catch_exceptions=False )
	assert result.exit_code == 0
	reloaded = ActivityDb( fs=db.fs )
	target, = reloaded.activities.iter_groups()
	assert target.name == expected
	assert target.uids == ['a:1', 'a:2', 'a:3']
	assert [a.metadata.member_of for a in reloaded.activities.iter_regular()] == [target.uid] * 3

@mark.parametrize( 'force,pretend', [(False, False), (True, True)] )
def test_group_declined_or_pretend( force, pretend ):
	db = ActivityDb( fs=MemoryFS() )
	ctx = SimpleNamespace( db=db, parser=RuleParser(), force=force, pretend=pretend )
	db.insert( Activity( uid='a:1', starttime=datetime( 2022, 2, 22, 10 ) ) )
	db.insert( Activity( uid='a:2', starttime=datetime( 2022, 2, 22, 10, 1 ), name='Walk' ) )

	result = CliRunner().invoke( group, obj=ctx, input='n\n', catch_exceptions=False )
	assert result.exit_code == 0
	assert len( db.activities ) == 2
	assert all( a.metadata.member_of is None for a in db.activities )

def test_force_group_leaves_existing_groups_and_multiparts_alone():
	db = ActivityDb( fs=MemoryFS() )
	ctx = SimpleNamespace( db=db, parser=RuleParser(), force=True, pretend=False )
	start = datetime( 2022, 2, 22, 10 )
	db.insert( Activity( uid='a:1', starttime=start ) )
	db.insert( Activity( uid='a:2', starttime=start, name='Walk' ) )
	db.insert( MultipartActivity( uid='multipart:1', starttime=start ) )

	for _ in range( 2 ):
		result = CliRunner().invoke( group, obj=ctx, catch_exceptions=False )
		assert result.exit_code == 0
	target, = db.activities.iter_groups()
	assert target.uids == ['a:1', 'a:2']
	assert target.name == 'Walk'

@mark.xfail # todo: needs improvement
def test_group_activities():
	a1 = Activity( name='a1', starttime=datetime( 2022, 2, 22, 10, 0, 0 ), uid='a:1', heartrate_max=180 )
	a2 = Activity( name='a2', starttime=datetime( 2022, 2, 22, 10, 0, 1 ), uid='a:2', heartrate=150 )
	a3 = Activity( name='a3', starttime=datetime( 2022, 2, 22, 14, 0, 0 ), uid='a:3' )
	a4 = Activity( name='a4', starttime=datetime( 2022, 2, 22, 14, 0, 1 ), uid='a:4' )
	a5 = Activity( name='a5', starttime=datetime( 2022, 2, 22, 14, 0, 2 ), uid='a:5' )
	a6 = Activity( name='a6', starttime=datetime( 2022, 2, 22, 17, 0, 0 ), uid='a:6' )

	groups = group_activities2( [a3, a2, a6, a1, a4, a5] )

	assert len( groups ) == 2
	g1, g2 = groups
	assert g1.members == [a1, a2]
	assert g2.members == [a3, a4, a5]

	g1.execute()
	assert g1.head.starttime == a1.starttime and g1.head.name == a1.name
	assert g1.head.heartrate_max == a1.heartrate_max and g1.head.heartrate == a2.heartrate

@mark.xfail # todo: needs improvement
@mark.context( env='default', persist='clone', cleanup=True )
def test_ungroup_activities( env: Environment ):
	env.db.register_summary_types( *[rt.name for rt in Registry.instance().resource_types.values() if rt.summary] )
	g = env.db.get_by_id( 2001 )
	result = ungroup_activities( env.ctx, [g], force=True )
