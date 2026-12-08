import {test} from "node:test";
import assert from "node:assert/strict";
import {handle} from "./index.mjs";
const env={TMDB_API_TOKEN:"dummy-test-token",TMDB_LIMIT:{limit:async()=>({success:true})}};
const req=p=>new Request("https://worker.example"+p);
test("search forwards only allowed fields and hides token",async()=>{
 const r=await handle(req("/v1/search/tv?query=Dragon+Ball&language=ar&include_adult=true"),env,async(url,opts)=>{
   assert.equal(new URL(url).searchParams.get("include_adult"),"false");
   assert.equal(opts.headers.Authorization,"Bearer dummy-test-token");
   return Response.json({results:[{id:1,name:"DBZ",first_air_date:"1989",extra:"hidden"}]});
 });
 assert.equal(r.status,200);assert.deepEqual(await r.json(),{results:[{id:1,name:"DBZ",first_air_date:"1989"}]});
});
test("invalid routes, params, missing config and throttling",async()=>{
 const deny=()=>{throw Error("must not call upstream")};
 assert.equal((await handle(req("/v1/account"),env,deny)).status,404);
 assert.equal((await handle(req("/v1/search/tv?query=x&api_key=x"),env,deny)).status,400);
 assert.equal((await handle(req("/v1/search/tv?query=x"),{},deny)).status,503);
 assert.equal((await handle(req("/v1/search/tv?query=x"),{...env,TMDB_LIMIT:{limit:async()=>({success:false})}},deny)).status,429);
});
test("season returns episode fields only",async()=>{
 const r=await handle(req("/v1/tv/1/season/2?language=en-US"),env,async(url)=>{
   assert.equal(new URL(url).pathname,"/3/tv/1/season/2");
   return Response.json({episodes:[{episode_number:1,name:"One",still_path:"/one.jpg",extra:true}]});
 });
 assert.deepEqual(await r.json(),{episodes:[{episode_number:1,name:"One",still_path:"/one.jpg"}]});
});
