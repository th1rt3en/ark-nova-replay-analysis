import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {AnimalsData} from '@/data/Animals';
import {SponsorsData} from '@/data/Sponsors';
import {ProjectsData} from '@/data/Projects';
import {EndGameData} from '@/data/EndGames';
import {BaseAnimalCard} from '@/components/cards/animal_cards/BaseAnimalCard';
import {BaseSponsorCard} from '@/components/cards/sponsor_cards/BaseSponsorCard';
import {ProjectCard} from '@/components/cards/project_cards/ProjectCard';
import {BaseEndGameCard} from '@/components/cards/endgame_cards/BaseEndGameCard';
import ours from '../../../src/ark_nova/data/projects.json';
import {AnimalTag} from '@/types/Tags';
import {ProjectCategory as PC} from '@/types/ProjectCard';
const ourP:any=(ours as any);
const MWO=(c:any,html:string|null)=>html&&c&&c.source==='Marine World'?html.replace('class="ark-card zoo-card ','class="ark-card zoo-card mw-only '):html;   // (cards that exist only in Marine Worlds: the seahorse on the name stripe, site/mw.css)
const PROMO:any={A341:'561',S282:'282'};   // (the two promo cards: the star on the name stripe, site/mw.css, and the printed card number; Capybara is 341 in the data and 561 on the card)
const PRO=(k:string,html:string|null)=>html&&PROMO[k]?html.replace('class="ark-card zoo-card ','class="ark-card zoo-card promo-only ').replace(/(<div class="ark-card-number[^"]*">)[^<]*/,'$1'+PROMO[k]):html;
(globalThis as any).renderCard=(kind:string,idRaw:string)=>PRO(kind+idRaw,MWO(cardOf(kind,idRaw),renderCard0(kind,idRaw)));
const baseId=(idRaw:string)=>idRaw.replace('_MW','').replace(/_VC(_\d\d)?$/,'');   // (the keys S274_VC and S274_VC_<season>: the Victory Column of the incumbent / of that Emu Cup winner)
const cardOf=(kind:string,idRaw:string)=>{const id=baseId(idRaw);return kind==='A'?AnimalsData.find(x=>x.id===id):kind==='S'?SponsorsData.find(x=>x.id===id):kind==='F'?(EndGameData as any[]).find(x=>x.id===id):kind==='P'?(ProjectsData as any[]).find(x=>x.id===id):null;};
const named=(kind:string,id:string,c:any)=>{const f=(nameFixes as any)[kind+id];return c&&f?{...c,...f}:c;};   // (BGA's names for the cards where the fan site's data differs: data_manual/card_names.json, the same file scripts/import_data.py applies to our data)
const renderCard0=(kind:string,idRaw:string)=>{
  const mw=idRaw.endsWith('_MW'),vcm=/_VC(_\d\d)?$/.exec(idRaw),vc=!!vcm,season=vcm&&vcm[1]?+vcm[1].slice(1):0;const id=baseId(idRaw);
  if(kind==='A'){const c0=named('A',id,AnimalsData.find(x=>x.id===id));const c=c0&&id==='482'?{...c0,water:1}:c0;return c?renderToStaticMarkup(<BaseAnimalCard animal={c as any}/>):null;}   // (A482 Anaconda: the fan site's data lacks its 1 water requirement; the engine has it in engine/icons.py REQUIREMENT_FIX, the only animal missing one, checked against ssimeonoff's card list)
  if(kind==='S'){const c:any=named('S',id,SponsorsData.find(x=>x.id===id));if(!c)return null;
    const d=mw&&id==='250'?{...c,water:2,tags:[AnimalTag.Reptile,AnimalTag.SeaAnimal]}:c;
    const d2=vc&&id==='274'?{...d,name:'VICTORY COLUMN'}:d;                                   // (S274_VC: the BGA name Victory Column, with the picture of the incumbent Emu Cup winner: scripts/build_victory_column_art.py)
    let html=renderToStaticMarkup(<BaseSponsorCard sponsor={d2}/>);
    html=html.replace(/(<div class="arknova-icon icon-appeal">)(\d{2,})<\/div>/g,'$1<span class="icon-num-2">$2</span></div>');   // (two-digit numbers in the appeal ticket, e.g. Arcade's 10: drawn a little smaller, see site/mw.css)
    if(id==='227')html=html.replace('Choose and mark on this card.','Choose and mark <img class="waza-card" src="/img/waza_2minus.png" alt=""/> or <img class="waza-card" src="/img/waza_4plus.png" alt=""/> on this card.');   // (S227: the two card kinds as small icons in the text, see site/mw.css)
    return vc&&id==='274'?emuCup(html,season):html;}               // (another data-id: site/mw.css gives S274_EmuCup its own face, art/S274_VC.jpg)
  if(kind==='P'){const c:any=(ProjectsData as any[]).find(x=>x.id===id);if(!c)return null;
    const o=ourP.find((x:any)=>x.key==='P'+id);let slots=o?o.slots:c.slots;
    if(mw&&id==='131')slots=MW131;
    return renderToStaticMarkup(<ProjectCard project={{...c,slots}}/>);}
  if(kind==='F'){const c:any=(EndGameData as any[]).find(x=>x.id===id);if(!c)return null;
    const d=!mw&&c.originalArray?{...c,scoreArray:c.originalArray}:c;                      // (the base game printing of a card whose scores changed in Marine Worlds: `originalArray`; F###_MW and the cards that did not change use `scoreArray`)
    return renderToStaticMarkup(<BaseEndGameCard card={d}/>);}
};
import variants from '../../../data_manual/variants_mw.json';
import nameFixes from '../../../data_manual/card_names.json';
import emu from '../../../web/emu_cup_winners/winners.json';
// S274_VC: another data-id (site/mw.css gives S274_EmuCup its own face, art/S274_VC.jpg) and the caption on the photo that names the incumbent Emu Cup champion (the newest season of winners.json); the small cards hide it (site/compact.css)
const LAUREL="<svg viewBox='0 0 40 34' fill='none' stroke='#8a4a2a' stroke-width='3' stroke-linecap='round'><path d='M20 31C9 29 4 21 5 8M20 31c11-2 16-10 15-23'/><path d='M8 14c-3-1-4-3-4-6 3 0 5 2 4 6zM10 21c-3 0-5-2-5-5 3-1 5 1 5 5zM15 27c-3 1-5-1-6-4 3-1 5 1 6 4zM32 14c3-1 4-3 4-6-3 0-5 2-4 6zM30 21c3 0 5-2 5-5-3-1-5 1-5 5zM25 27c3 1 5-1 6-4-3-1-5 1-6 4z' fill='#8a4a2a' stroke='none'/></svg>";
const emuCup=(html:string,season:number)=>{const all:any[]=[...(emu as any).winners].sort((a:any,b:any)=>b.season-a.season),w:any=season?all.find((x:any)=>x.season===season):all[0];   // (no season = the newest winner = the default Victory Column; S274_VC_<season> = that winner: its face art/S274_VC_<season>.jpg is set on the wrapper)
  const cap=`<div class="emu-caption">${LAUREL}<span>${(emu as any).event} Champion: <b>${w.name}</b> <i>(Season ${w.season})</i></span></div>`;
  const face=season?` style="background-image:url(/art/S274_VC_${String(season).padStart(2,'0')}.jpg)"`:'';
  return html.replace(/S274_MascotStatue/g,'S274_EmuCup').replace('sponsor_strips/S274_EmuCup','sponsor_strips/S274_MascotStatue').replace('<div class="ark-card-wrapper">','<div class="ark-card-wrapper"'+face+'>'+cap);};
const MW131=(variants as any).variants.P131.marine_worlds.slots;
import './mw';
