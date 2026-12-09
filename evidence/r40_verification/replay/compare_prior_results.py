"""Compare the R39 and R40 original local producer results including the four control groups."""
import argparse
import hashlib
import json
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def load(path):
    return json.loads(path.read_bytes())


def demand(value, message):
    if not value:
        raise ValueError(message)


def changed_paths(left, right, path=()):
    if type(left) is not type(right):
        yield path
    elif isinstance(left, dict):
        demand(left.keys() == right.keys(), 'field inventory changed at ' + '.'.join(path))
        for key in left:
            yield from changed_paths(left[key], right[key], (*path, key))
    elif isinstance(left, list):
        demand(len(left) == len(right), 'list length changed at ' + '.'.join(path))
        for a, b in zip(left, right, strict=True):
            yield from changed_paths(a, b, (*path, '[]'))
    elif canonical(left) != canonical(right):
        yield path


CONTROL = {'controls', 'spatial_controls', 'interface_controls', 'unequal_controls'}
READY = {'bootstrap_ns', 'native_import_ns'}
USAGE = {'cleanup_ns','cpu_system_s','cpu_user_s','exchange_ns','launch_to_checked_ready_ns',
         'peak_rss_bytes','sampled_after_bind_peak_threads','sampled_peak_threads','stdout_bytes','wall_ns'}
TERMINAL = {'compute_verify_ns','serialize_digest_ns'}
CONTROL_MEASUREMENTS = {('cases','[]','ready',key) for key in READY} | {
    ('cases','[]','frames','[]',key) for key in READY} | {
    ('cases','[]','usage',key) for key in USAGE} | {
    ('cases','[]','terminal',key) for key in TERMINAL} | {('cases','[]','step_observation_elapsed_ns')}
DENSE_MEASUREMENTS = {('cases','[]',k) for k in ('fixture_setup_ns','interval_verification_ns','rational_verification_ns')} | {
    ('cases','[]','solve_and_condition_ns','[]'),('wall_before_replay_ns',)}
SPARSE_MEASUREMENTS = {('cases','[]','build_ns',k) for k in ('csr','dense_from_csr')} | {
    ('cases','[]','fields','[]','matvec_ns',k,'[]') for k in ('csr','dense')}
EVOLUTION_MEASUREMENTS = {('work_cpu_ns',),('work_wall_ns',)} | {
    ('models',solver,'[]',key) for solver in ('scalar','vector') for key in ('solver_wall_ns','verification_wall_ns')}
ALLOWED = {**dict.fromkeys(CONTROL, CONTROL_MEASUREMENTS), 'dense':DENSE_MEASUREMENTS,
           'sparse':SPARSE_MEASUREMENTS,'evolution':EVOLUTION_MEASUREMENTS}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('r39',type=Path)
    cli.add_argument('r40',type=Path)
    cli.add_argument('output',type=Path)
    args = cli.parse_args()
    left_manifest,right_manifest = [load(root/'manifest.json') for root in (args.r39,args.r40)]
    report = {'schema':'ASC-R39-R40-ORIGINAL-LOCAL-REGRESSION-1',
              'execution_authenticity_on_replay':'UNKNOWN','status':'PASS',
              'r39_revision':left_manifest['revision'],'r40_revision':right_manifest['revision'],
              'manifest_sha256':{key:digest((root/'manifest.json').read_bytes()) for key, root in [
                  ('r39',args.r39),('r40',args.r40)]},'operations':{}}
    for filename in sorted(left_manifest['captures']):
        files = [root/filename for root in (args.r39,args.r40)]
        a,b = [load(file) for file in files]
        if 'source' not in a:
            continue
        op = a['operation']
        digests = []
        for original, file, manifest in zip((a,b),files,(left_manifest,right_manifest), strict=True):
            raw = file.read_bytes()
            demand(original['operation'] == op and original['status'] == 'PASS', 'selector or status')
            demand(manifest['revision'] == original['source']['revision'], 'wrong producer')
            demand(manifest['captures'][filename] == {'bytes':len(raw),'sha256':digest(raw)}, 'manifest member')
            demand(digest(canonical(original['result'])) == original['result_sha256'], 'result identity')
            digests.append(digest(raw))
        changed = set(changed_paths(a['result'],b['result']))
        demand(changed <= ALLOWED.get(op,set()), 'scientific mismatch at '+op+' '+str(changed-ALLOWED.get(op,set())))
        row = {'original_envelopes_sha256':digests,'exact_result':not changed}
        if changed:
            row['differing_runtime_measurement_paths'] = sorted('.'.join(path) for path in changed)
        else:
            row['identical_result_sha256'] = a['result_sha256']
            demand(a['result_sha256'] == b['result_sha256'], 'digest mismatch')
        if op in CONTROL:
            cases = []
            for old,new in zip(a['result']['cases'],b['result']['cases'],strict=True):
                demand(old['code'] == new['code'] and new['usage']['pipes_closed'] is True
                       and new['usage']['process_group_absent'] is True, 'control outcome/cleanup')
                case={'selector':new['operation'],'outcome':new['code']}
                if new.get('step_observation') is not None:
                    case['identical_first_step_sha256']=digest(canonical(new['step_observation']))
                cases.append(case)
            row['controls']=cases
        report['operations'][op]=row
    rows=report['operations']
    demand(len(rows)==58 and len([k for k in rows if k in CONTROL])==4, 'incomplete R39 inventory')
    report['exact_result_count'] = sum(row['exact_result'] for row in rows.values())
    report['runtime_measurement_difference_only_count'] = len(rows)-report['exact_result_count']
    report['shared_numerical_thermal_count'] = sum(op.startswith(('interface_','nonsep_','unequal_')) and op not in CONTROL for op in rows)
    demand(report['shared_numerical_thermal_count']==20,'shared thermal inventory')
    with args.output.open('x') as out:
        json.dump(report,out,indent=2,sort_keys=True,allow_nan=False)
        out.write('\n')
    print(report['exact_result_count'],'exact results;',
          report['runtime_measurement_difference_only_count'],'runtime-only differences')


if __name__=='__main__':
    main()
