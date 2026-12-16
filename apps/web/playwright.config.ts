import {defineConfig} from "@playwright/test"
import path from "node:path"

const root=path.resolve(__dirname,"../..")
const token="synthetic-e2e-token"
const recording=process.env.RECORD_DEMO==="1"
export default defineConfig({
  testDir:"./e2e",
  fullyParallel:false,
  workers:1,
  timeout:recording?100000:45000,
  use:{baseURL:"http://127.0.0.1:3102",trace:"retain-on-failure",
    video:recording?{mode:"on",size:{width:1280,height:800}}:"off"},
  webServer:[
    {command:(process.env.TEST_PYTHON || "python")+" -m tests.serve",cwd:root,url:"http://127.0.0.1:8102/health/ready",
      env:{DEMO_TENANT:"demo-e2e",MODEL_ID:"",ACCESS_TOKENS:JSON.stringify({[token]:{tenant:"demo-e2e",actor:"E2E Reviewer",role:"admin"}})},
      timeout:120000},
    {command:"npm run dev -- --hostname 127.0.0.1 --port 3102",url:"http://127.0.0.1:3102",
      env:{API_INTERNAL_URL:"http://127.0.0.1:8102",NEXT_TELEMETRY_DISABLED:"1"},timeout:120000},
  ],
})

