"""Account availability never silently changes the intended design tier."""
def choose(task,models,failed_geometry=0,advanced_used=False):
    if task=='transcription':candidates=['whisper-1'];reason='Timestamped speech transcription'
    elif task=='evidence':candidates=['gpt-5.6-luna','gpt-5.6-terra'];reason='Lowest available intended economy vision tier'
    elif task=='measurement_vision':candidates=['gpt-5.6-terra'];reason='Caliper contact interpretation: Luna failed the recorded multi-view evaluation; use the stronger economy tier'
    elif task=='design':
        if failed_geometry>=2 and not advanced_used:candidates=['gpt-6-astra'];reason='Two recorded geometry failures justify one advanced analysis for this version'
        else:candidates=['gpt-5.6-sol'];reason='Routine design reasoning; deterministic CAD validation remains mandatory'
    else:raise ValueError('Unknown AI task')
    model=next((m for m in candidates if m in models),None)
    if not model:raise ValueError('This API account does not expose the required '+task+' model. Saved work is intact; no paid request was sent.')
    return {'model':model,'reason':reason,'automatic_retries':0}
