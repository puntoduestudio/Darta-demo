/* Darta order page: where Stripe sends the customer back to (/ordine?s=cs_...).
   Asks the server whether the session is paid, shows the summary and empties the cart only after a real payment. */
(()=>{
'use strict';
const D=window.DARTA,{$,el,eur}=D,tr=D.t;
const box=$('#ordBox');
if(!box)return;
const WA='393939031656';
const RETRY_MS=3500,MAX_TRIES=4;   // a delayed payment method (bank transfer, voucher) can take a moment to show up

const set=(title,text,{no='',items=[],link=''}={})=>{
  $('#ordTitle').textContent=title;
  $('#ordTxt').textContent=text;
  const n=$('#ordNo');n.textContent=no;n.hidden=!no;
  $('#ordList').replaceChildren(...items.map(i=>el('li',{text:`${i.q}x ${i.name}`})));
  const wa=$('#ordWa');wa.href=`https://wa.me/${WA}${no?'?text='+encodeURIComponent(tr('Ordine {no}',{no})):''}`;
  const retry=$('#ordRetry');retry.href=link||D.path.shop+D.hash.cart;retry.hidden=!link;
};

/* Gift cards: one card per code (<order number>-<4 random characters>). The salon checks it in Stripe, see docs/PAYMENTS.md. */
function gifts(o){
  const host=$('#ordGifts'),many=o.gifts||[];
  host.hidden=!many.length;
  host.replaceChildren(...many.map(({amount,code})=>{
    const value=eur(amount);
    const copy=el('button',{type:'button',class:'btn btn-g',text:tr('Copia il codice'),onclick:()=>navigator.clipboard.writeText(code).then(()=>D.toast(tr('Codice copiato')),()=>D.toast(code))});
    const msg=tr('Ti regalo una gift card Darta Barber Studio da {value}. Codice: {code}. Mostralo in salone, Via Gobetti 184, Pescara. Vale 12 mesi.',{value,code});
    return el('div',{class:'gift'},
      el('div',{class:'gcard'},el('span',{class:'gcard-t',text:'Gift card'}),el('span',{class:'gcard-v num',text:value}),
        el('img',{class:'gcard-logo',src:'/img/logo-darta.webp',alt:'Darta Barber Studio',width:950,height:411}),el('span',{class:'gcard-c num',text:code})),
      el('div',{class:'cta-row'},el('a',{class:'btn btn-p',href:`https://wa.me/?text=${encodeURIComponent(msg)}`,target:'_blank',rel:'noopener noreferrer',text:tr('Manda su WhatsApp')}),copy));
  }));
}

function show(o){
  if(o.paid&&o.plan){   // a membership: the shop cart is not involved
    set(tr('Abbonamento attivo.'),tr('{total} al mese, con rinnovo automatico. Controlla l’email: Stripe invia la ricevuta e il link per gestirlo o disdirlo.',{total:eur(o.total)}),{no:o.orderNo,items:o.items});
    return true;
  }
  if(o.paid){
    let seen='';try{seen=localStorage.getItem('darta-last-order')||'';localStorage.setItem('darta-last-order',o.orderNo)}catch(e){/* storage blocked */}
    if(seen!==o.orderNo)D.store.clear();   // the customer has paid: the cart is done. Only the first time: a gift card page is saved and opened again
    const ship=o.mode==='ship',n=(o.gifts||[]).length,only=n>0&&n===o.items.reduce((s,i)=>s+i.q,0);
    gifts(o);
    set(tr('Grazie, ordine pagato.'),
      only?tr('Salva il codice o mandalo a chi vuoi: vale 12 mesi in salone. Totale {total}. Controlla l’email: Stripe invia la ricevuta del pagamento.',{total:eur(o.total)})
      :ship?tr('Il salone prepara il pacco e ti scrive con il tracking. Totale {total}. Controlla l’email: Stripe invia la ricevuta del pagamento.',{total:eur(o.total)})
          :tr('Lo ritiri in salone, Via Gobetti 184, da martedì a sabato dalle 10:00 alle 19:00: ti scriviamo quando è pronto. Totale {total}. Controlla l’email: Stripe invia la ricevuta del pagamento.',{total:eur(o.total)}),
      {no:o.orderNo,items:o.items});
    return true;
  }
  if(o.pending){
    set(tr('Pagamento in elaborazione.'),tr('Il tuo metodo di pagamento sta confermando l’importo. Appena arriva ti scriviamo, non serve fare altro.'),{no:o.orderNo,items:o.items});
    return false;
  }
  set(tr('Pagamento non completato.'),tr('Non è stato addebitato nulla. Il carrello è ancora lì: puoi riprovare quando vuoi.'),{link:D.path.shop+D.hash.cart});
  return true;
}

async function run(){
  const id=new URLSearchParams(location.search).get('s')||'';
  for(let i=0;i<MAX_TRIES;i++){
    const o=await D.pay.order(id);
    if(o.error==='bad_session'||o.error==='not_found'){set(tr('Ordine non trovato.'),tr('Il link non è valido. Se hai pagato, controlla l’email di conferma di Stripe o scrivici su WhatsApp.'));return}
    if(o.error){
      if(i===MAX_TRIES-1){set(tr('Non riesco a controllare il pagamento.'),tr('Se hai pagato, Stripe ti ha mandato la ricevuta via email. Scrivici su WhatsApp e verifichiamo subito.'))}
      else await new Promise(r=>setTimeout(r,RETRY_MS));
      continue;
    }
    if(show(o))return;
    await new Promise(r=>setTimeout(r,RETRY_MS));
  }
}
run();
})();
