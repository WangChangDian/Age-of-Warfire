"""Offline payload examples only. Never sends data. Inputs use reserved example domains."""
from pathlib import Path
import json
spec=json.loads(Path(__file__).with_name('generation.json').read_text())
def preview(model,images,prompt='',pose=False,operation='reference_images_to_static_glb'):
    if operation!=spec['paid_operation'] or model not in spec['models']:raise ValueError('只允许图片生成静态 GLB')
    m=spec['models'][model]
    if not isinstance(images,list) or not m['min']<=len(images)<=m['max']:raise ValueError('检查图片数量')
    if not all(isinstance(x,str) and x.startswith('https://assets.invalid/') for x in images):raise ValueError('示例仅允许离线占位地址')
    if len(prompt)>m['prompt_limit']:raise ValueError('提示词不兼容')
    if pose and model!='rodin':raise ValueError('不支持姿势开关')
    body=dict(m['fixed'])
    body[m['image_field']]=list(images) if model=='rodin' else images[0]
    if prompt:body['prompt']=prompt
    if pose:body['TAPose']=True
    return {'endpoint':m['endpoint'],'body':body}
def result_url(model,result):
    key=spec['models'][model]['result'].split('.')[0]
    if not isinstance(result.get(key),dict) or not result[key].get('url'): raise ValueError('缺少模型文件')
    return result[key]['url']
