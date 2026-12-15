import {computed,ref} from 'vue'
import {api,desktop,type AgentCatalog,type AgentPreferences} from '../bridge'

export const catalog=ref<AgentCatalog>()
export const preferences=computed(()=>catalog.value?.values)
export const saving=ref(false)
export const failure=ref('')

export async function syncAgent(patch?:Partial<AgentPreferences>){
  if(saving.value)return false
  saving.value=true
  failure.value=''
  try{
    if(!desktop()?.agent_preferences)throw new Error()
    const result=await api().agent_preferences(patch)
    if('error' in result){failure.value=result.error;return false}
    catalog.value=result
    if(!result.values.speak)window.speechSynthesis?.cancel()
    return true
  }catch{
    failure.value='无法连接中枢配置，请检查桌面连接后重试。'
    return false
  }finally{saving.value=false}
}

export const speechError=ref('')
export function speakReply(text:string){
  if(!preferences.value?.speak || !text || document.hidden)return
  const synth=window.speechSynthesis
  const voice=synth?.getVoices().find(v=>v.localService&&v.lang.toLowerCase().startsWith('zh'))
  if(!voice){speechError.value='未找到本机中文语音，请在 Windows 中安装中文语音包。';return}
  synth.cancel()
  speechError.value=''
  const message=new SpeechSynthesisUtterance(text)
  message.voice=voice
  message.lang=voice.lang
  message.onerror=e=>{
    if(!['interrupted','canceled'].includes(e.error))speechError.value='朗读失败，请检查本机语音设置。'
  }
  synth.speak(message)
}
