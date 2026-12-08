// Narrow read-only metadata proxy; TMDB_API_TOKEN is a Worker secret.
const json = (body,status=200) => Response.json(body,{status,headers:{"Cache-Control":"no-store"}});
export async function handle(request,env,upstream=fetch){
  const url=new URL(request.url);
  if(request.method!=="GET")return json({error:"Method not allowed"},405);
  if(url.pathname==="/health")return json({configured:!!env.TMDB_API_TOKEN},env.TMDB_API_TOKEN?200:503);
  const search=url.pathname==="/v1/search/tv";
  const match=/^\/v1\/tv\/([1-9][0-9]{0,9})\/season\/([0-9]{1,3})$/.exec(url.pathname);
  if(!search&&!match)return json({error:"Not found"},404);
  if(!env.TMDB_API_TOKEN)return json({error:"Service not configured"},503);
  const allowed=new Set(search?["query","language","include_adult"]:["language"]);
  for(const k of url.searchParams.keys())if(!allowed.has(k))return json({error:"Invalid parameter"},400);
  const lang=url.searchParams.get("language")||"en-US";
  if(!["ar","en-US"].includes(lang))return json({error:"Invalid language"},400);
  const target=new URL("https://api.themoviedb.org/3/"+(search?"search/tv":`tv/${match[1]}/season/${match[2]}`));
  target.searchParams.set("language",lang);
  if(search){
    const query=(url.searchParams.get("query")||"").trim();
    if(!query||query.length>150)return json({error:"Invalid query"},400);
    target.searchParams.set("query",query);
    target.searchParams.set("include_adult","false");
  }
  const {success}=await env.TMDB_LIMIT.limit({key:request.headers.get("CF-Connecting-IP")||"unknown"});
  if(!success)return json({error:"Rate limit exceeded"},429);
  try{
    const res=await upstream(target.toString(),{headers:{Authorization:"Bearer "+env.TMDB_API_TOKEN,Accept:"application/json"},redirect:"error",signal:AbortSignal.timeout(10000)});
    if(!res.ok)return json({error:"TMDB request failed"},res.status===429?429:res.status===404?404:502);
    const data=await res.json();
    // Only return fields consumed by the desktop app.
    if(search)return json({results:(data.results||[]).slice(0,20).map(({id,name,first_air_date})=>({id,name,first_air_date}))});
    return json({episodes:(data.episodes||[]).map(({episode_number,name,still_path})=>({episode_number,name,still_path}))});
  }catch{return json({error:"TMDB unavailable"},502)}
}
export default {fetch(request,env){return handle(request,env)}};
