// Main website BACKEND only; requires Node's standard library, not a browser.
import {createHmac,randomUUID} from 'node:crypto';
export function createSettlementTicket(authenticatedUser,secret){
  if(!secret||secret.length<32)throw new Error('SSO shared secret is missing');
  if(!authenticatedUser?.id)throw new Error('Existing website login is required');
  // Adapt this mapping to real website roles. Never take role from request.body.
  const role=authenticatedUser.roles?.includes('settlement_admin')?'admin':authenticatedUser.roles?.includes('settlement_operator')?'operator':'viewer';
  const now=Math.floor(Date.now()/1000);
  const p={sub:String(authenticatedUser.id),name:String(authenticatedUser.name||authenticatedUser.id),role,aud:'dingtalk-settlement',iat:now,exp:now+60,jti:randomUUID()};
  const encoded=Buffer.from(JSON.stringify(p)).toString('base64url');
  return encoded+'.'+createHmac('sha256',secret).update(encoded).digest('base64url');
}
// Example inside the existing website backend:
// app.post('/api/settlement-ticket', requireExistingWebsiteLogin, (req,res)=>{
//   res.set('Cache-Control','no-store');
//   res.json({ticket:createSettlementTicket(req.user,process.env.SSO_SHARED_SECRET)});
// });
