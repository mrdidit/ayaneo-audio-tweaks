/* The USB headphone EQ's records (Pocket DMG 0708). Plain data building, no device access:
 * tests/test_usb_eq_native.py compiles this on the host. */
#ifndef DMG_USB_EQ_ENGINE_H
#define DMG_USB_EQ_ENGINE_H
#include "eq_platform.h"
#include "usb_eq_coefficients.h"
/* The stage tools/patch_usb_stage.py adds to the USB device path, and its parameters
 * (AudioReach api_msiir.h). */
#define USB_EQ_INSTANCE 0x4935U
#define USB_EQ_PARAM_ENABLE 0x08001026U
#define USB_EQ_PARAM_CHANNELS 0x08001020U
#define USB_EQ_PARAM_CONFIG 0x08001022U
/* Every channel type in one record: the form that was heard on all four USB paths (2026-12-25). */
#define USB_EQ_MASK_LO 0xfffffffeU
#define USB_EQ_MASK_HI 0xffff0007U
#define USB_EQ_MAX_STAGES 20
#define USB_EQ_CONFIG_MAX (16+22*USB_EQ_MAX_STAGES)
static int usb_eq_rate_index(u32 rate){for(int i=0;i<USB_EQ_RATE_COUNT;i++)if(usb_eq_rates[i]==rate)return i;return -1;}
static int usb_eq_gains_valid(const int *gain){for(int i=0;i<DMG_EQ_V2_BAND_COUNT;i++)if(gain[i]<-12 || gain[i]>12)return 0;return 1;}
static int usb_eq_flat(const int *gain){for(int i=0;i<DMG_EQ_V2_BAND_COUNT;i++)if(gain[i])return 0;return 1;}
/* A setting that changes nothing: no band moved and no manual level reduction. */
static int usb_eq_nothing(const int *gain,int manual,int preamp_half_db){return usb_eq_flat(gain) && (!manual || !preamp_half_db);}
/* The stages of one setting: the level first, then every band that is not flat. The level is the
 * automatic one (the sum of the boosts plus 0.05 dB down, as on the speakers) or, with <manual>,
 * <preamp_half_db> (-48..0), which is also how "Curve peak" arrives. Returns the count, 0 when refused. */
static u32 usb_eq_stages(int rate_index,const int *gain,int manual,int preamp_half_db,struct dmg_eq_biquad *out){
 if(rate_index<0 || rate_index>=USB_EQ_RATE_COUNT || !usb_eq_gains_valid(gain) || manual<0 || manual>1 || preamp_half_db<-48 || preamp_half_db>0)return 0;
 if(usb_eq_nothing(gain,manual,preamp_half_db))return 0;
 int sum=0;for(int i=0;i<DMG_EQ_V2_BAND_COUNT;i++)if(gain[i]>0)sum+=gain[i];
 u32 n=0;memset(&out[n],0,sizeof(out[n]));out[n].coeff[0]=manual?dmg_eq_v2_manual_headroom_q30[-preamp_half_db]:dmg_eq_v2_auto_headroom_q30[sum];out[n++].shift=2;
 for(int i=0;i<DMG_EQ_V2_BAND_COUNT;i++){
  if(!gain[i])continue;const struct usb_eq_section *s=&usb_eq_coefficients[rate_index][i][gain[i]+12];
  if(s->times<1 || s->times>4)return 0;
  for(int k=0;k<s->times;k++){if(n>=USB_EQ_MAX_STAGES)return 0;out[n++]=s->biquad;}
 }return n;
}
/* One record for every channel: count, mask, stage count, five numbers per stage, then the shifts. */
static u32 usb_eq_config(int rate_index,const int *gain,int manual,int preamp_half_db,unsigned char *out){
 struct dmg_eq_biquad stages[USB_EQ_MAX_STAGES];u32 n=usb_eq_stages(rate_index,gain,manual,preamp_half_db,stages);if(!n)return 0;
 u32 size=16+22*n+2*(n&1);memset(out,0,size);put32(out,1);put32(out+4,USB_EQ_MASK_LO);put32(out+8,USB_EQ_MASK_HI);put16(out+14,n);
 for(u32 i=0;i<n;i++){for(int j=0;j<5;j++)put32(out+16+i*20+j*4,(u32)stages[i].coeff[j]);put16(out+16+n*20+i*2,(u32)stages[i].shift);}
 return size;
}
/* Whether a config answer of the stage holds exactly the stages of <wanted> (a record made by
 * usb_eq_config) on every channel it names. The DSP may answer with one record per channel. */
static int usb_eq_config_same(const unsigned char *answer,u32 size,const unsigned char *wanted,u32 wanted_size){
 if(wanted_size<16+22 || size<4)return 0;u32 n=get16(wanted+14),body=wanted_size-12,count=get32(answer),at=4;
 if(!count || count>8 || body!=4+22*n+2*(n&1))return 0;
 for(u32 i=0;i<count;i++){
  if(size<at+8+body || get16(answer+at+10)!=n)return 0;
  if(memcmp(answer+at+12,wanted+16,22*n))return 0;
  at+=8+body;
 }return at==size;
}
/* Whether a per-channel enable answer says <value> for every channel it names. */
static int usb_eq_channels_are(const unsigned char *answer,u32 size,u32 value){
 if(size<4)return 0;u32 count=get32(answer);if(!count || count>8 || size!=4+12*count)return 0;
 for(u32 i=0;i<count;i++)if(get32(answer+4+12*i+8)!=value)return 0;return 1;
}
#endif
