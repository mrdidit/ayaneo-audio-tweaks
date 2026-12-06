#!/usr/bin/env python3
"""Generate source-bound EVO speaker EQ fixtures; never contacts a device.

Coefficients use 48 kHz and a separate attenuation stage. The legacy five-band
tables remain unchanged. Ten-band v2 adds half-dB controls with Auto or Manual
headroom. Exact rational bounds prove the Auto cascade's steady-state frequency
gain does not exceed unity for every allowed slider combination. Manual permits
positive gain when the user chooses insufficient attenuation.

48 kHz is the speaker device rate, not the stream rate: every target MSIIR sits
downstream of an MFC that PAL configures to the device media configuration, so
a 44.1 kHz source reaches these filters already resampled. A source-rate keyed
table would move every centre frequency. See tests/test_eq_rate_domain.py.
"""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import struct

from patch_mbdrc_expander import Acdb
from patch_mbdrc_expander_groups import module_inventory

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tools/native'
SOURCE=ROOT/'EVO/vendor/QRD_DVT_acdb_cal.acdb'
SOURCE_SHA='2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857'
ACDB_SHAS=[SOURCE_SHA,
 'dd94497665ae32b1284778039d8110d13dfdbaec8514ee3bb0c106b70bcd687c',
 '05a4650b4d8b4f52a54c29f87711b56bb96a4f9fc8d4cba500a696f38f51136c',
 'a971ade6bc63320eed6b974c510a52c336d9b968caa343c8085932f1964a4fd7',
 '5c6617916118295bf5dd1c378fbe962605e678082375b1397c948887c85ece3c',
 '439ea804cf6a117ed4b41a7932a9f15423642b029af73a433d787b7036f6dc17',
 'e108780efba37821b4e7b857c3717fda50f3f40a820d68cecb8c8249ec8bd25b',
 '3aebdb7645b8ac3e7597f708f06435e74ee09157ebe74ddca99e262e6205d2c6']
PIDS=(0x08001026,0x08001020,0x08001021,0x08001022)
PROFILES=(('primary',0xb0000025,0x40e6,0),('ull1',0xb000004c,0x430f,1),
          ('ull2',0xb000004d,0x4312,1),('media_shared',0xb0000008,0x40e5,0),
          ('media_offload',0xb000009a,0x42fc,0),('media_deep_buffer',0xb000009c,0x4308,0))
BANDS=(('low_shelf',100),('peak',250),('peak',1000),('peak',4000),('high_shelf',10000))
V2_BANDS=(('low_shelf',31.5),('peak',63),('peak',125),('peak',250),('peak',500),
          ('peak',1000),('peak',2000),('peak',4000),('peak',8000),('high_shelf',16000))
V2_GAIN_HALF_DB=tuple(range(-12,13))
SAMPLE_RATE=48000
SCALE=2**30
HEADROOM_MARGIN_DB=.05


def design(kind,freq,gain):
    assert (kind,freq) in BANDS and type(gain) is int and -6<=gain<=6
    return design_response(kind,freq,gain)


def design_v2(kind,freq,gain_half_db):
    assert (kind,freq) in V2_BANDS and type(gain_half_db) is int and -12<=gain_half_db<=12
    return design_response(kind,freq,gain_half_db/2)


def design_response(kind,freq,gain):
    if gain==0:return (SCALE,0,0,0,0)
    a=10**(gain/40);omega=2*math.pi*freq/SAMPLE_RATE;c=math.cos(omega)
    if kind=='peak':
        alpha=math.sin(omega)/(2*.7)
        b=(1+alpha*a,-2*c,1-alpha*a)
        den=(1+alpha/a,-2*c,1-alpha/a)
    else:
        # RBJ/W3C shelf slope S=1.
        alpha=math.sin(omega)/math.sqrt(2);beta=2*math.sqrt(a)*alpha
        if kind=='low_shelf':
            b=(a*((a+1)-(a-1)*c+beta),2*a*((a-1)-(a+1)*c),a*((a+1)-(a-1)*c-beta))
            den=((a+1)+(a-1)*c+beta,-2*((a-1)+(a+1)*c),(a+1)+(a-1)*c-beta)
        else:
            b=(a*((a+1)+(a-1)*c+beta),-2*a*((a-1)+(a+1)*c),a*((a+1)+(a-1)*c-beta))
            den=((a+1)-(a-1)*c+beta,2*((a-1)-(a+1)*c),(a+1)-(a-1)*c-beta)
    coeff=tuple(round(value/den[0]*SCALE) for value in (*b,*den[1:]))
    assert all(-2**31<=value<2**31 for value in coeff),(kind,freq,gain,coeff)
    b0,b1,b2,a1,a2=coeff
    assert min(SCALE+a1+a2,SCALE-a1+a2,SCALE-a2)>0,(kind,freq,gain,'unstable')
    return coeff


def power_polynomial(coeff,numerator):
    if numerator:b0,b1,b2=coeff[:3]
    else:b0,b1,b2=SCALE,*coeff[3:]
    return (4*b0*b2,2*b1*(b0+b2),b0*b0+b1*b1+b2*b2-2*b0*b2)


def quadratic_minimum(coeff):
    a,b,c=map(Fraction,coeff);points=[Fraction(-1),Fraction(1)]
    if a>0:
        vertex=-b/(2*a)
        if -1<=vertex<=1:points.append(vertex)
    return min(a*x*x+b*x+c for x in points)


def exact_squared_bound(coeff,gain):
    if gain==0:return Fraction(1),Fraction(0)
    numerator=power_polynomial(coeff,True);denominator=power_polynomial(coeff,False)
    # The check below is exact even though this initial upper-bound proposal
    # uses floating point. Increase it if quantization needs extra allowance.
    for margin in (1e-7,1e-6,1e-5,1e-4,1e-3):
        bound=Fraction(math.ceil(10**(max(gain,0)/10)*(1+margin)*2**40),2**40)
        poly=tuple(bound*d-n for d,n in zip(denominator,numerator))
        minimum=quadratic_minimum(poly)
        if minimum>=0:return bound,minimum
    raise AssertionError(('Unable to bound section',gain,coeff))


def coefficient_tables():
    tables=[[design(kind,freq,gain) for gain in range(-6,7)] for kind,freq in BANDS]
    bounds=[[exact_squared_bound(coeff,gain)[0] for coeff,gain in zip(row,range(-6,7))] for row in tables]
    headroom=[math.floor(10**(-(positive+HEADROOM_MARGIN_DB)/20)*SCALE) for positive in range(31)]
    # Dynamic programming computes the exact largest product of section bounds
    # for each possible positive-gain sum, covering every one of13^5 curves.
    maximum={0:Fraction(1)};counts={0:1}
    for band_bounds in bounds:
        following={};next_counts={}
        for total,product in maximum.items():
            for gain,bound in zip(range(-6,7),band_bounds):
                new_total=total+max(gain,0)
                following[new_total]=max(following.get(new_total,Fraction(0)),product*bound)
                next_counts[new_total]=next_counts.get(new_total,0)+counts[total]
        maximum=following;counts=next_counts
    assert sum(counts.values())==13**5
    combined={total:product*Fraction(headroom[total],SCALE)**2 for total,product in maximum.items()}
    assert all(value<1 for value in combined.values())
    # All-flat is restored to the exact original baseline, rather than gaining
    # this small margin or enabling dormant factory tuning.
    proof={'sample_rate':SAMPLE_RATE,'band_shapes':[[kind,hz] for kind,hz in BANDS],
           'gains_db':list(range(-6,7)),'peak_q':.7,'shelf_slope':1,
           'headroom_rule':'Sum of positive band gains plus0.05 dB; all-flat restores exact baseline.',
           'combinations_proven':sum(counts.values()),'quantized_sections':65,
           'maximum_combined_gain_db_bound':max(10*math.log10(float(value)) for value in combined.values()),
           'per_positive_sum_gain_db_bound':{str(total):10*math.log10(float(value)) for total,value in combined.items()},
           'method':'For each quantized section, exact rational quadratic extrema prove an upper bound on |H|^2 for all frequencies. Exact dynamic programming maximizes products across every allowed slider combination and verifies attenuator^2*product<1.',
           'section_squared_bounds':[[str(value) for value in row] for row in bounds],
           'scope':'The newly added steady-state filter response. Factory filters remain unchanged; this does not prove absence of every transient, hardware clipping or acoustic effect.'}
    return tables,headroom,proof


def coefficient_tables_v2():
    tables=[[design_v2(kind,freq,gain) for gain in V2_GAIN_HALF_DB] for kind,freq in V2_BANDS]
    bounds=[[exact_squared_bound(coeff,gain/2)[0] for coeff,gain in zip(row,V2_GAIN_HALF_DB)] for row in tables]
    auto=[math.floor(10**(-(positive/2+HEADROOM_MARGIN_DB)/20)*SCALE) for positive in range(121)]
    manual=[math.floor(10**(-attenuation/40)*SCALE) for attenuation in range(49)]
    assert manual[0]==SCALE and all(0<value<=SCALE for value in auto+manual)
    # The state key is now positive gain in half-dB units. Max-product dynamic
    # programming covers all 25^10 curves exactly without enumerating them.
    maximum={0:Fraction(1)};counts={0:1}
    for band_bounds in bounds:
        following={};next_counts={}
        for total,product in maximum.items():
            for gain,bound in zip(V2_GAIN_HALF_DB,band_bounds):
                new_total=total+max(gain,0)
                following[new_total]=max(following.get(new_total,Fraction(0)),product*bound)
                next_counts[new_total]=next_counts.get(new_total,0)+counts[total]
        maximum=following;counts=next_counts
    assert sum(counts.values())==25**10 and set(maximum)==set(range(121))
    combined={total:product*Fraction(auto[total],SCALE)**2 for total,product in maximum.items()}
    assert all(value<1 for value in combined.values()),'Auto headroom does not cover quantized response'
    proof={'layout':'ten-band-v2','sample_rate':SAMPLE_RATE,
           'rate_domain':'Speaker device rate after the device-configured MFC; independent of the stream sample rate.',
           'band_shapes':[[kind,hz] for kind,hz in V2_BANDS],
           'gains_half_db':list(V2_GAIN_HALF_DB),'gains_db':[gain/2 for gain in V2_GAIN_HALF_DB],
           'peak_q':.7,'shelf_slope':1,'quantized_sections':250,
           'auto_headroom_rule':'Sum of positive band gains plus 0.05 dB; all-flat Auto restores exact baseline.',
           'manual_preamp_half_db':list(range(-48,1)),
           'manual_headroom_rule':'User-selected attenuation from -24 to 0 dB in 0.5 dB increments. No automatic attenuation or extra margin. Positive band gains can exceed unity.',
           'flat_rule':'All ten zero gains restore baseline in Auto or Manual 0 dB. Manual negative preamp with flat bands remains applied.',
           'combinations_proven':sum(counts.values()),
           'maximum_combined_gain_db_bound':max(10*math.log10(float(value)) for value in combined.values()),
           'per_positive_half_db_sum_gain_db_bound':{str(total):10*math.log10(float(value)) for total,value in combined.items()},
           'per_positive_half_db_sum_squared_bound':{str(total):str(value) for total,value in combined.items()},
           'section_squared_bounds':[[str(value) for value in row] for row in bounds],
           'method':'Exact rational quadratic extrema bound each quantized section for every frequency; exact max-product dynamic programming covers every allowed ten-band curve. The floored Q30 Auto scalar makes each combined squared-response bound less than one. Integer Jury inequalities establish denominator stability.',
           'stage_count':{'user':11,'with_one_enabled_factory_stage':12,'msiir_limit':20},
           'scope':'The newly added steady-state Auto response only. Factory filters and pregain remain unchanged. This does not prove absence of transients, hardware clipping or acoustic effects. Manual mode has no no-boost guarantee.',
           'sources':['https://www.w3.org/TR/audio-eq-cookbook/',
                      'https://github.com/AudioReach/audioreach-engine/blob/d416046c2acc858400adcc605b86954c63c34cae/modules/processing/filters/multi_stage_iir/api/api_msiir.h',
                      'https://github.com/AudioReach/audioreach-engine/blob/d416046c2acc858400adcc605b86954c63c34cae/modules/cmn/common/utils/src/iir_tdf2.c']}
    return tables,auto,manual,proof


def render_header_v2():
    tables,auto,manual,proof=coefficient_tables_v2()
    header='''/* Generated by tools/eq_generate_fixtures.py. Legacy v1 fixtures remain unchanged.
   One 48 kHz table: the target MSIIR runs at the speaker device rate, after
   the device-configured MFC, whatever the stream sample rate is. */
#ifndef DMG_EQ_COEFFICIENTS_V2_H
#define DMG_EQ_COEFFICIENTS_V2_H
#include "eq_coefficients.h"
#define DMG_EQ_V2_BAND_COUNT 10
#define DMG_EQ_V2_GAIN_MIN_HALF_DB (-12)
#define DMG_EQ_V2_GAIN_MAX_HALF_DB 12
#define DMG_EQ_V2_PREAMP_MIN_HALF_DB (-48)
#define DMG_EQ_V2_PREAMP_MAX_HALF_DB 0
static const unsigned int dmg_eq_v2_band_millihz[10]={31500,63000,125000,250000,500000,1000000,2000000,4000000,8000000,16000000};
/* Index: [band][gain_half_dB+12]. Conventional a1/a2 signs, Q30, shift2. */
static const struct dmg_eq_biquad dmg_eq_v2_coefficients[10][25]={
'''
    for row,(kind,hz) in zip(tables,V2_BANDS):
        header+=f'  {{ /* {kind} {hz} Hz */\n'
        for coeff,gain in zip(row,V2_GAIN_HALF_DB):
            header+='    {{'+','.join(str(value) for value in coeff)+'},2}, /* '+f'{gain/2:g}'+' dB */\n'
        header+='  },\n'
    header+='''};
/* Separate first user stage: b0=scalar, other coefficients0, shift2.
   Auto index=sum of positive gain_half_dB. Includes0.05dB margin.
   Manual index=-preamp_half_dB. No automatic attenuation or margin.
   Restore exact baseline only if all bands0 AND (Auto OR Manual preamp0).
   Manual negative preamp with flat bands remains an applied attenuation.
   Enabled factory stage stays first and unchanged; dormant stages stay dormant. */
'''
    header+='static const int dmg_eq_v2_auto_headroom_q30[121]={'+','.join(str(value) for value in auto)+'};\n'
    header+='static const int dmg_eq_v2_manual_headroom_q30[49]={'+','.join(str(value) for value in manual)+'};\n#endif\n'
    return header,proof


def read_profiles():
    raw=SOURCE.read_bytes();assert hashlib.sha256(raw).hexdigest()==SOURCE_SHA
    db=Acdb(raw);refs=db.calibrations();inventory=module_inventory(db);graphs=db.graphs()
    profiles=[];patterns=[]
    selected_baselines={}
    for index,(name,sg,miid,enabled) in enumerate(PROFILES):
        assert (sg,2,0x07001014,miid) in inventory
        rows=[row for row in refs if (row.subgraph,row.instance)==(sg,miid)]
        assert len(rows)==4 and all(not row.keys for row in rows)
        parameters={row.parameter:row.payload for row in rows}
        assert set(parameters)==set(PIDS)
        assert parameters[PIDS[0]]==struct.pack('<I',enabled)
        for row in rows:selected_baselines[(sg,miid,row.parameter)]=row.payload
        assert parameters[PIDS[2]]==struct.pack('<4I',1,0xfffffffe if enabled else 6,0xffff0007 if enabled else 0,SCALE//8)
        profiles.append({'name':name,'sg':sg,'miid':miid,'enabled':enabled,'parameters':parameters})
        for keys,sgs in graphs:
            if sg not in sgs:continue
            values=dict(keys)
            assert values[0xa2000000]==0xa2000001
            assert len(values)==(3 if enabled else 4)
            patterns.append({'profile':index,'keys':sorted(values.items())})
    assert len(patterns)==9 and len({tuple(pattern['keys']) for pattern in patterns})==9
    # Every supported expander mask must retain exact IIR parameters. This is
    # a baseline gate, not permission to accept an arbitrary future ACDB.
    for mask,digest in enumerate(ACDB_SHAS[1:],1):
        path=ROOT/f'app/src/main/assets/payload/config/evo0708/QRD_DVT_acdb_cal.expander_{mask}.acdb'
        data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==digest
        variant=Acdb(data)
        actual={(row.subgraph,row.instance,row.parameter):row.payload for row in variant.calibrations()
                if (row.subgraph,row.instance,row.parameter) in selected_baselines}
        assert actual==selected_baselines
        assert variant.graphs()==graphs and module_inventory(variant)==inventory
    return profiles,patterns


def c_bytes(name,body):
    return 'static const unsigned char '+name+'[]={'+','.join(str(value) for value in body)+'};\n'


def render_headers():
    tables,headroom,proof=coefficient_tables()
    profiles,patterns=read_profiles()
    coefficients='''/* Generated by tools/eq_generate_fixtures.py. Do not hand-edit. */
#ifndef DMG_EQ_COEFFICIENTS_H
#define DMG_EQ_COEFFICIENTS_H
_Static_assert(sizeof(int)==4 && sizeof(short)==2,"EQ requires32-bit int and16-bit short");
#define DMG_EQ_BAND_COUNT 5
#define DMG_EQ_GAIN_MIN (-6)
#define DMG_EQ_GAIN_MAX 6
#define DMG_EQ_SAMPLE_RATE 48000
#define DMG_EQ_HEADROOM_MARGIN_MILLIDB 50
struct dmg_eq_biquad { int coeff[5]; short shift; };
static const unsigned int dmg_eq_band_hz[5]={100,250,1000,4000,10000};
/* Index: [band][gain_dB+6]. Store a1/a2 with conventional signs. */
static const struct dmg_eq_biquad dmg_eq_coefficients[5][13]={
'''
    for row,(kind,hz) in zip(tables,BANDS):
        coefficients+=f'  {{ /* {kind} {hz} Hz */\n'
        for coeff,gain in zip(row,range(-6,7)):
            coefficients+='    {{'+','.join(str(value) for value in coeff)+'},2}, /* '+str(gain)+' dB */\n'
        coefficients+='  },\n'
    coefficients+='};\n/* Separate first user stage: b0=headroom, remaining coefficients0, shift2.\n   Index is sum of positive band gains. All-flat MUST restore baseline. */\n'
    coefficients+='static const int dmg_eq_headroom_q30[31]={'+','.join(str(value) for value in headroom)+'};\n#endif\n'
    profile_header='''/* Generated by tools/eq_generate_fixtures.py. Exact EVO0708 speaker-only fixtures. */
#ifndef DMG_EQ_PROFILES_H
#define DMG_EQ_PROFILES_H
#define DMG_EQ_PROFILE_COUNT 6
#define DMG_EQ_GRAPH_PATTERN_COUNT 9
#define DMG_EQ_PARAMETER_COUNT 4
#define DMG_EQ_ACDB_HASH_COUNT 8
/* Parameter order: global enable, channel enable, pregain, configuration. */
static const unsigned int dmg_eq_pids[4]={0x08001026,0x08001020,0x08001021,0x08001022};
/* Fresh GET capacities: never probe the variable-size configuration with a tiny buffer. */
static const unsigned int dmg_eq_get_capacities[4]={4,64,64,908};
struct dmg_eq_profile {
    const char *name;
    unsigned int sg,miid,expected_enabled;
    const unsigned char *baseline[4];
    unsigned int baseline_size[4];
};
struct dmg_eq_graph_pattern {
    unsigned int profile,keycount;
    unsigned int key[4],value[4];
};
'''
    for i,profile in enumerate(profiles):
        for p,pid in enumerate(PIDS):profile_header+=c_bytes(f'dmg_eq_profile_{i}_param_{p}',profile['parameters'][pid])
    profile_header+='static const struct dmg_eq_profile dmg_eq_profiles[6]={\n'
    for i,profile in enumerate(profiles):
        profile_header+='  {"'+profile['name']+'",'+hex(profile['sg'])+','+hex(profile['miid'])+','+str(profile['enabled'])+',\n    {'+','.join(f'dmg_eq_profile_{i}_param_{p}' for p in range(4))+'},{'+','.join(str(len(profile['parameters'][pid])) for pid in PIDS)+'}},\n'
    profile_header+='};\nstatic const struct dmg_eq_graph_pattern dmg_eq_graph_patterns[9]={\n'
    for pattern in patterns:
        keys=[key for key,value in pattern['keys']];values=[value for key,value in pattern['keys']]
        profile_header+='  {'+str(pattern['profile'])+','+str(len(keys))+',{'+','.join(hex(v) for v in keys+[0]*(4-len(keys)))+'},{'+','.join(hex(v) for v in values+[0]*(4-len(values)))+'}},\n'
    profile_header+='};\nstatic const char *const dmg_eq_supported_acdb_sha256[8]={\n'+''.join('  "'+value+'",\n' for value in ACDB_SHAS)+'};\n'
    # Recognize only the two exact historical ULL1 audition configurations.
    pilots=[]
    for name,file in [('bass','eq-acdb-evo-ull-bass-pilot.json'),('cut','eq-acdb-evo-ull-pilot.json')]:
        path=ROOT/'diagnostics/system-eq-investigation'/file
        obj=json.loads(path.read_text())
        assert int(obj['scope']['instance'],16)==PROFILES[1][2]
        body=bytes.fromhex(obj['proposed_apply_order'][0]['payload_hex']);assert len(body)==96
        for parameter,pid in zip(obj['expected_baseline'],PIDS):
            assert int(parameter['parameter'],16)==pid
            assert bytes.fromhex(parameter['payload_hex'])==profiles[1]['parameters'][pid]
        profile_header+=c_bytes(f'dmg_eq_legacy_{name}_config',body)
        pilots.append({'name':name,'profile':1,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()})
    profile_header+='''#define DMG_EQ_LEGACY_PILOT_PROFILE 1
#define DMG_EQ_LEGACY_PILOT_SIZE 96
/* Disabled profiles: use user stages only; do not enable dormant stock filters.
   Enabled ULL profiles: preserve their exact factory stage before user stages.
   Keep all unrelated channels intact, and restore exact baseline enable state.
   These fixtures describe48 kHz stereo speaker routes only. */
#endif
'''
    proof.update({'profile':'Pocket EVO / AR07 /01.00_20250708_private_user',
                  'supported_acdb_sha256':ACDB_SHAS,'all7expander_variants_preserve_all24IIRparameters':True,
                  'profiles':[{'index':i,'name':p['name'],'sg':hex(p['sg']),'miid':hex(p['miid']),
                               'module_enabled':p['enabled'],'parameter_sizes':[len(p['parameters'][pid]) for pid in PIDS]}
                              for i,p in enumerate(profiles)],
                  'exact_graph_patterns':[{**pattern,'keys':[[hex(k),hex(v)] for k,v in pattern['keys']]} for pattern in patterns],
                  'recognized_legacy_pilots':pilots,
                  'sources':['https://www.w3.org/TR/audio-eq-cookbook/',
                             'https://github.com/AudioReach/audioreach-engine/blob/d416046c2acc858400adcc605b86954c63c34cae/modules/processing/filters/multi_stage_iir/api/api_msiir.h',
                             'https://github.com/AudioReach/audioreach-engine/blob/d416046c2acc858400adcc605b86954c63c34cae/modules/cmn/common/utils/src/iir_tdf2.c']})
    return {'eq_coefficients.h':coefficients,'eq_profiles.h':profile_header},proof


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    files,proof=render_headers()
    v2_header,v2_proof=render_header_v2()
    files['eq_coefficients_v2.h']=v2_header
    if args.check:
        for name,text in files.items():assert (OUT/name).read_text()==text,name+' is stale'
    else:
        OUT.mkdir(parents=True,exist_ok=True)
        # Fixed LF endings: pinned header hashes must not depend on the build host.
        for name,text in files.items():(OUT/name).write_text(text,newline='\n')
        (ROOT/'diagnostics/system-eq-investigation/eq-app-fixture-proof.json').write_text(json.dumps(proof,indent=2)+'\n',newline='\n')
        (ROOT/'diagnostics/system-eq-investigation/eq-app-fixture-proof-v2.json').write_text(json.dumps(v2_proof,indent=2)+'\n',newline='\n')
    print('Verified65quantized sections,371293slider combinations,6profiles/9graph patterns and8ACDB hashes.')
    print('Maximum added response bound:',proof['maximum_combined_gain_db_bound'],'dB')
    print('V2:250 quantized sections,',v2_proof['combinations_proven'],'ten-band Auto combinations; Manual preamp -24..0 dB.')
    print('V2 maximum added Auto response bound:',v2_proof['maximum_combined_gain_db_bound'],'dB')


if __name__=='__main__':main()
