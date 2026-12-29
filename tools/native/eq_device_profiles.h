#ifndef DMG_EQ_DEVICE_PROFILES_H
#define DMG_EQ_DEVICE_PROFILES_H
#include "eq_platform.h"
#include "eq_profiles.h"
#include "eq_dmg_profiles.h"
#include "eq_smini_profiles.h"
#include "eq_fitelite_profiles.h"
#include "eq_ace_profiles.h"
#include "eq_s2pro_profiles.h"
#include "eq_ds_profiles.h"
#include "eq_factory_dsp_profiles.h"
/* Released EVO profile IDs 0..5 are journal ABI. Append DMG IDs, never remap. */
#define EQ_DMG_PROFILE_BASE DMG_EQ_PROFILE_COUNT
#define EQ_SMINI_PROFILE_BASE (EQ_DMG_PROFILE_BASE+DMG0708_EQ_PROFILE_COUNT)
#define EQ_FITELITE_PROFILE_BASE (EQ_SMINI_PROFILE_BASE+SMINI0123_EQ_PROFILE_COUNT)
#define EQ_ACE_PROFILE_BASE (EQ_FITELITE_PROFILE_BASE+FITELITE0409_EQ_PROFILE_COUNT)
#define EQ_S2PRO_PROFILE_BASE (EQ_ACE_PROFILE_BASE+ACE0728_EQ_PROFILE_COUNT)
#define EQ_DS_PROFILE_BASE (EQ_S2PRO_PROFILE_BASE+S2PRO1126_EQ_PROFILE_COUNT)
#define EQ_PROFILE_COUNT (EQ_DS_PROFILE_BASE+DS1226_EQ_PROFILE_COUNT)
#define EQ_SMINI_MEDIA_PROFILE (EQ_SMINI_PROFILE_BASE+SMINI0123_EQ_MEDIA_PROFILE)
#define EQ_SMINI_PRIMARY_PROFILE (EQ_SMINI_PROFILE_BASE+SMINI0123_EQ_PRIMARY_PROFILE)
#define EQ_FITELITE_ULL1_PROFILE (EQ_FITELITE_PROFILE_BASE+FITELITE0409_EQ_ULL1_PROFILE)
#define EQ_FITELITE_ULL2_PROFILE (EQ_FITELITE_PROFILE_BASE+FITELITE0409_EQ_ULL2_PROFILE)
#define EQ_FITELITE_MEDIA_PROFILE (EQ_FITELITE_PROFILE_BASE+FITELITE0409_EQ_MEDIA_PROFILE)
#define EQ_FITELITE_PRIMARY_PROFILE (EQ_FITELITE_PROFILE_BASE+FITELITE0409_EQ_PRIMARY_PROFILE)
#define EQ_ACE_PRIMARY_PROFILE (EQ_ACE_PROFILE_BASE+ACE0728_EQ_PRIMARY_PROFILE)
#define EQ_ACE_ULL1_PROFILE (EQ_ACE_PROFILE_BASE+ACE0728_EQ_ULL1_PROFILE)
#define EQ_ACE_ULL2_PROFILE (EQ_ACE_PROFILE_BASE+ACE0728_EQ_ULL2_PROFILE)
#define EQ_S2PRO_ULL1_PROFILE (EQ_S2PRO_PROFILE_BASE+S2PRO1126_EQ_ULL1_PROFILE)
#define EQ_S2PRO_ULL2_PROFILE (EQ_S2PRO_PROFILE_BASE+S2PRO1126_EQ_ULL2_PROFILE)
#define EQ_S2PRO_MEDIA_PROFILE (EQ_S2PRO_PROFILE_BASE+S2PRO1126_EQ_MEDIA_PROFILE)
#define EQ_S2PRO_PRIMARY_PROFILE (EQ_S2PRO_PROFILE_BASE+S2PRO1126_EQ_PRIMARY_PROFILE)
#define EQ_DS_ULL1_PROFILE (EQ_DS_PROFILE_BASE+DS1226_EQ_ULL1_PROFILE)
#define EQ_DS_ULL2_PROFILE (EQ_DS_PROFILE_BASE+DS1226_EQ_ULL2_PROFILE)
#define EQ_DS_MEDIA_PROFILE (EQ_DS_PROFILE_BASE+DS1226_EQ_MEDIA_PROFILE)
#define EQ_DS_PRIMARY_PROFILE (EQ_DS_PROFILE_BASE+DS1226_EQ_PRIMARY_PROFILE)
enum {EQ_DEVICE_UNSELECTED,EQ_DEVICE_EVO0708,EQ_DEVICE_DMG0708,EQ_DEVICE_DMG0303,EQ_DEVICE_SMINI0123,EQ_DEVICE_FITELITE0409,EQ_DEVICE_ACE0728,EQ_DEVICE_S2PRO1126,EQ_DEVICE_DS1226};
/* Pocket DMG firmware 0303 carries the same four AGM libraries as 0708 (their
 * hashes are pinned by support_guard) and a calibration whose filter
 * parameters, graphs and module identities equal 0708's for every factory DSP
 * variant (tools/eq_generate_dmg_fixtures.py proves it file by file). Both
 * firmwares therefore share the DMG profile tables and profile IDs; they differ
 * only in which calibration files are accepted. */
static int eq_device_is_dmg(u32 device){return device==EQ_DEVICE_DMG0708 || device==EQ_DEVICE_DMG0303;}
/* Pocket S mini 0123 carries the same four AGM libraries as the DMG and EVO
 * (pinned by support_guard) and its own calibration. Its IDs 10..13 cover the
 * two ULL stages, the Media stage and the Primary stage. */
/* Pocket FIT Elite 0409 is a different platform (SM8750, AIDL HAL, its own AGM
 * libraries, pinned by support_guard). Its IDs 14..17 cover the ULL stages that
 * every installed FIT calibration adds (tools/fitelite_ull_stage.py), the Media
 * stage and the Primary stage. No other device can select them. */
/* Pocket ACE 0728 carries the same four AGM libraries as the DMG and EVO
 * (pinned by support_guard) and its own calibration, laid out like the EVO's.
 * Its IDs 18..23 cover the Primary stage, the two ULL stages and the three
 * Media stages. No other device can select them. */
/* Pocket S2 Pro 1126 is a different platform (SG8350P, Android 14, its own AGM
 * libraries, pinned by support_guard) with the kalama HIDL HAL shape. Its IDs
 * 24..27 cover the two ULL stages, the Media stage and the Primary stage. The
 * Media level flag changes a Gain module only there. No other device can
 * select them. */
/* Pocket DS 1226 carries the same four AGM libraries as the DMG and EVO
 * (pinned by support_guard) and its own calibration, laid out like the S
 * mini's. Its IDs 28..31 cover the two ULL stages, the Media stage and the
 * Primary stage; Media and Primary are both switched off at the factory. The
 * Media level flag changes a Gain module only there. No other device can
 * select them. */
#ifdef DMG_EQ_HOST_TEST
static u32 eq_device=EQ_DEVICE_EVO0708;
#else
static u32 eq_device=EQ_DEVICE_UNSELECTED;
#endif
/* Only flags changing the selected factory baseline belong to native
 * ownership. Expander masks 0..7 do not change any MSIIR parameter.
 * The Media gain flag exists on both devices. On EVO it changes Gain modules
 * only. On DMG it also loads the Media filter stage with unity pregain, which
 * is part of that profile's baseline: see eq_baseline_pregain. */
static u32 eq_factory_flags;
static int eq_factory_profile_selected;
static int eq_factory_flags_valid(u32 flags){
 if(flags&~(EQ_FACTORY_ULL_BASS_BYPASS|EQ_FACTORY_MEDIA_GAIN_UNITY))return 0;
 return !(flags&EQ_FACTORY_MEDIA_GAIN_UNITY) || eq_device==EQ_DEVICE_EVO0708 || eq_device_is_dmg(eq_device) || eq_device==EQ_DEVICE_SMINI0123 || eq_device==EQ_DEVICE_FITELITE0409 || eq_device==EQ_DEVICE_ACE0728 || eq_device==EQ_DEVICE_S2PRO1126 || eq_device==EQ_DEVICE_DS1226;
}
static int select_eq_device(u32 candidate){
 if(candidate!=EQ_DEVICE_EVO0708 && !eq_device_is_dmg(candidate) && candidate!=EQ_DEVICE_SMINI0123 && candidate!=EQ_DEVICE_FITELITE0409 && candidate!=EQ_DEVICE_ACE0728 && candidate!=EQ_DEVICE_S2PRO1126 && candidate!=EQ_DEVICE_DS1226)return 0;
 if(eq_device!=EQ_DEVICE_UNSELECTED)return eq_device==candidate;
 eq_device=candidate;eq_factory_flags=0;eq_factory_profile_selected=0;return 1;
}
static int select_eq_factory_hash(const char *sha256){
 const char *profile=eq_device==EQ_DEVICE_EVO0708?"evo0708":eq_device==EQ_DEVICE_DMG0708?"0708":eq_device==EQ_DEVICE_DMG0303?"0303":eq_device==EQ_DEVICE_SMINI0123?"smini0123":eq_device==EQ_DEVICE_FITELITE0409?"fitelite0409":eq_device==EQ_DEVICE_ACE0728?"ace0728":eq_device==EQ_DEVICE_S2PRO1126?"s2pro1126":eq_device==EQ_DEVICE_DS1226?"ds1226":"";
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *entry=&eq_factory_dsp_hashes[i];
  if(strcmp(entry->profile,profile) || strcmp(entry->sha256,sha256))continue;
  u32 flags=entry->mask&(EQ_FACTORY_ULL_BASS_BYPASS|EQ_FACTORY_MEDIA_GAIN_UNITY);
  if(!eq_factory_flags_valid(flags) || (eq_factory_profile_selected && eq_factory_flags!=flags))return 0;
  eq_factory_flags=flags;eq_factory_profile_selected=1;return 1;
 }return 0;
}
static const struct dmg_eq_profile *eq_profile(u32 profile){
 if(profile<DMG_EQ_PROFILE_COUNT)return &dmg_eq_profiles[profile];
 profile-=DMG_EQ_PROFILE_COUNT;
 if(profile<DMG0708_EQ_PROFILE_COUNT)return &dmg0708_eq_profiles[profile];
 profile-=DMG0708_EQ_PROFILE_COUNT;
 if(profile<SMINI0123_EQ_PROFILE_COUNT)return &smini0123_eq_profiles[profile];
 profile-=SMINI0123_EQ_PROFILE_COUNT;
 if(profile<FITELITE0409_EQ_PROFILE_COUNT)return &fitelite0409_eq_profiles[profile];
 profile-=FITELITE0409_EQ_PROFILE_COUNT;
 if(profile<ACE0728_EQ_PROFILE_COUNT)return &ace0728_eq_profiles[profile];
 profile-=ACE0728_EQ_PROFILE_COUNT;
 if(profile<S2PRO1126_EQ_PROFILE_COUNT)return &s2pro1126_eq_profiles[profile];
 profile-=S2PRO1126_EQ_PROFILE_COUNT;
 return profile<DS1226_EQ_PROFILE_COUNT?&ds1226_eq_profiles[profile]:0;
}
static int eq_profile_allowed(u32 profile){
 if(eq_device==EQ_DEVICE_EVO0708)return profile<DMG_EQ_PROFILE_COUNT;
 if(eq_device_is_dmg(eq_device))return profile>=EQ_DMG_PROFILE_BASE && profile<EQ_SMINI_PROFILE_BASE;
 if(eq_device==EQ_DEVICE_SMINI0123)return profile>=EQ_SMINI_PROFILE_BASE && profile<EQ_FITELITE_PROFILE_BASE;
 if(eq_device==EQ_DEVICE_FITELITE0409)return profile>=EQ_FITELITE_PROFILE_BASE && profile<EQ_ACE_PROFILE_BASE;
 if(eq_device==EQ_DEVICE_ACE0728)return profile>=EQ_ACE_PROFILE_BASE && profile<EQ_S2PRO_PROFILE_BASE;
 if(eq_device==EQ_DEVICE_S2PRO1126)return profile>=EQ_S2PRO_PROFILE_BASE && profile<EQ_DS_PROFILE_BASE;
 if(eq_device==EQ_DEVICE_DS1226)return profile>=EQ_DS_PROFILE_BASE && profile<EQ_PROFILE_COUNT;
 return 0;
}
static int eq_profile_is_ull(u32 profile){
 return profile==1 || profile==2 || profile==EQ_DMG_PROFILE_BASE+1 || profile==EQ_DMG_PROFILE_BASE+2 || profile==EQ_SMINI_PROFILE_BASE+SMINI0123_EQ_ULL1_PROFILE || profile==EQ_SMINI_PROFILE_BASE+SMINI0123_EQ_ULL2_PROFILE || profile==EQ_FITELITE_ULL1_PROFILE || profile==EQ_FITELITE_ULL2_PROFILE || profile==EQ_ACE_ULL1_PROFILE || profile==EQ_ACE_ULL2_PROFILE || profile==EQ_S2PRO_ULL1_PROFILE || profile==EQ_S2PRO_ULL2_PROFILE || profile==EQ_DS_ULL1_PROFILE || profile==EQ_DS_ULL2_PROFILE;
}
/* Per-path settings (--apply-v3) address routes by audio path group: the
 * primary low-latency path, both ULL instances, and every media path (shared,
 * offload, deep buffer). The mapping is fixed for the released profile IDs; a
 * profile outside both tables has no group and can never receive a setting. */
enum {EQ_GROUP_PRIMARY,EQ_GROUP_ULL,EQ_GROUP_MEDIA,EQ_GROUP_COUNT};
_Static_assert(DMG_EQ_PROFILE_COUNT==6 && DMG0708_EQ_PROFILE_COUNT==4 && SMINI0123_EQ_PROFILE_COUNT==4 && FITELITE0409_EQ_PROFILE_COUNT==4 && ACE0728_EQ_PROFILE_COUNT==6 && S2PRO1126_EQ_PROFILE_COUNT==4 && DS1226_EQ_PROFILE_COUNT==4 && EQ_PROFILE_COUNT==32,"path groups enumerate the released profile tables");
static u32 eq_profile_group(u32 profile){
 if(profile>=EQ_PROFILE_COUNT)return EQ_GROUP_COUNT;
 if(profile==0 || profile==EQ_DMG_PROFILE_BASE || profile==EQ_SMINI_PRIMARY_PROFILE || profile==EQ_FITELITE_PRIMARY_PROFILE || profile==EQ_ACE_PRIMARY_PROFILE || profile==EQ_S2PRO_PRIMARY_PROFILE || profile==EQ_DS_PRIMARY_PROFILE)return EQ_GROUP_PRIMARY;
 return eq_profile_is_ull(profile)?EQ_GROUP_ULL:EQ_GROUP_MEDIA;
}
/* The pregain a profile is loaded with under the selected factory flags. The
 * helper never writes a pregain; it only requires the live one to be this. */
static const unsigned char *eq_baseline_pregain(u32 profile){
 const struct dmg_eq_profile *p=eq_profile(profile);if(!p)return 0;
 if(profile==EQ_DMG_PROFILE_BASE+3 && (eq_factory_flags&EQ_FACTORY_MEDIA_GAIN_UNITY)){
  if(p->baseline_size[2]!=sizeof(eq_factory_dmg_media_stock_pregain) || memcmp(p->baseline[2],eq_factory_dmg_media_stock_pregain,sizeof(eq_factory_dmg_media_stock_pregain)))return 0;
  return eq_factory_dmg_media_unity_pregain;
 }
 /* S mini Primary: the Media gain flag loads the active pregain at unity. */
 if(profile==EQ_SMINI_PRIMARY_PROFILE && (eq_factory_flags&EQ_FACTORY_MEDIA_GAIN_UNITY)){
  if(p->baseline_size[2]!=sizeof(eq_factory_dmg_media_stock_pregain) || memcmp(p->baseline[2],eq_factory_dmg_media_stock_pregain,sizeof(eq_factory_dmg_media_stock_pregain)))return 0;
  return eq_factory_dmg_media_unity_pregain;
 }
 /* FIT Elite Primary: the Media level flag loads the active pregain at unity, as on the S mini. */
 if(profile==EQ_FITELITE_PRIMARY_PROFILE && (eq_factory_flags&EQ_FACTORY_MEDIA_GAIN_UNITY)){
  if(p->baseline_size[2]!=sizeof(eq_factory_dmg_media_stock_pregain) || memcmp(p->baseline[2],eq_factory_dmg_media_stock_pregain,sizeof(eq_factory_dmg_media_stock_pregain)))return 0;
  return eq_factory_dmg_media_unity_pregain;
 }
 return p->baseline[2];
}
/* The factory modules of a path the helper only reads, never writes: the MBDRC
 * module whose downward expander the expander switches neutralise, and on Media
 * paths the Gain module the Media gain switch sets to unity. Instance IDs are the
 * ones tools/patch_mbdrc_expander_*.py and tools/patch_factory_dsp.py edit; 0 is none. */
static void eq_factory_modules(u32 profile,u32 *expander,u32 *gain){
 *expander=0;*gain=0;const struct dmg_eq_profile *p=eq_profile(profile);if(!p)return;const char *n=p->name;
 /* The Pocket DS has the S mini's module instances (tools/patch_mbdrc_expander_ds.py and the ds1226 entry of tools/patch_factory_dsp.py). */
 int evo=eq_device==EQ_DEVICE_EVO0708,smini=eq_device==EQ_DEVICE_SMINI0123 || eq_device==EQ_DEVICE_DS1226,dmg=eq_device==EQ_DEVICE_DMG0708 || eq_device==EQ_DEVICE_DMG0303;
 if(eq_device==EQ_DEVICE_FITELITE0409){
  /* tools/patch_fitelite.py: MBDRC 0x40cc, 0x49fb, 0x49fc, 0x4017 and Gain 0x49f9. */
  if(!strcmp(n,"primary"))*expander=0x40cc;else if(!strcmp(n,"ull1"))*expander=0x49fb;else if(!strcmp(n,"ull2"))*expander=0x49fc;
  else if(!strcmp(n,"media_shared")){*expander=0x4017;*gain=0x49f9;}return;
 }
 if(eq_device==EQ_DEVICE_ACE0728){
  /* tools/patch_mbdrc_expander_ace.py and the ace0728 entry of tools/patch_factory_dsp.py. */
  if(!strcmp(n,"primary"))*expander=0x40cc;else if(!strcmp(n,"ull1"))*expander=0x4312;else if(!strcmp(n,"ull2"))*expander=0x4313;
  else if(!strcmp(n,"media_shared")){*expander=0x4017;*gain=0x42e6;}
  else if(!strcmp(n,"media_offload")){*expander=0x42f8;*gain=0x4300;}
  else if(!strcmp(n,"media_deep_buffer")){*expander=0x4304;*gain=0x430c;}return;
 }
 if(eq_device==EQ_DEVICE_S2PRO1126){
  /* tools/patch_mbdrc_expander_s2pro.py and the s2pro1126 entry of tools/patch_factory_dsp.py. */
  if(!strcmp(n,"primary"))*expander=0x40cc;else if(!strcmp(n,"ull1"))*expander=0x411d;else if(!strcmp(n,"ull2"))*expander=0x4343;
  else if(!strcmp(n,"media_shared")){*expander=0x4350;*gain=0x4337;}return;
 }
 if(!evo && !smini && !dmg)return;
 if(!strcmp(n,"primary"))*expander=0x40cc;
 else if(!strcmp(n,"ull1"))*expander=evo?0x4310:smini?0x42f7:0x42f5;
 else if(!strcmp(n,"ull2"))*expander=evo?0x4313:smini?0x42fa:0x42f9;
 else if(!strcmp(n,"media_shared")){*expander=0x4017;*gain=0x42e6;}
 else if(evo && !strcmp(n,"media_offload")){*expander=0x42f8;*gain=0x4300;}
 else if(evo && !strcmp(n,"media_deep_buffer")){*expander=0x4304;*gain=0x430c;}
}
static const char *eq_device_name(void){return eq_device==EQ_DEVICE_EVO0708?"evo0708":eq_device==EQ_DEVICE_DMG0708?"dmg0708":eq_device==EQ_DEVICE_DMG0303?"dmg0303":eq_device==EQ_DEVICE_SMINI0123?"smini0123":eq_device==EQ_DEVICE_FITELITE0409?"fitelite0409":eq_device==EQ_DEVICE_ACE0728?"ace0728":eq_device==EQ_DEVICE_S2PRO1126?"s2pro1126":eq_device==EQ_DEVICE_DS1226?"ds1226":"unknown";}
#endif
