import {request} from './api.js'
async function post(path,body,signal){
  const {csrf_token}=await request('/auth/csrf',{method:'POST',signal})
  return request(`/assistant/${path}`,{method:'POST',body,signal,headers:{'X-CSRF-Token':csrf_token}})
}
export const askAssistant=(body,signal)=>post('ask',body,signal)
export const indexDocuments=(body,signal)=>post('index',body,signal)
