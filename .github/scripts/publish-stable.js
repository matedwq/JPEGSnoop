const fs = require('fs');
const crypto = require('crypto');

module.exports = async ({github,context,core}) => {
  const repository={owner:context.repo.owner,repo:context.repo.repo};
  const proof=JSON.parse(fs.readFileSync('release-proof.json','utf8'));
  if(process.env.RELEASE_MODE!=='publish' || process.env.RELEASE_CONFIRM!=='PUBLISH v'+proof.version)
    throw new Error('Publication requires an explicit matching workflow confirmation');
  if(proof.commit!==context.sha || proof.version!=='1.8.6.6')throw new Error('Publication proof mismatch');
  const {data:main}=await github.rest.git.getRef({...repository,ref:'heads/main'});
  if(main.object.sha!==context.sha)throw new Error('Main moved during validation; publication stopped');
  const tag='v'+proof.version;
  let release;
  try {release=(await github.rest.repos.getReleaseByTag({...repository,tag})).data;}
  catch(error) {if(error.status!==404)throw error;}
  if(release && !release.draft)
    throw new Error('Release '+tag+' is already published. Refusing to change its assets or tag; bump the version first.');
  if(release && release.draft) {
    const {data:ref}=await github.rest.git.getRef({...repository,ref:'tags/'+tag});
    if(ref.object.sha!==context.sha)
      throw new Error('Draft release tag points to a different commit; refusing to publish.');
  }
  if(!release) {
    release=(await github.rest.repos.createRelease({...repository,tag_name:tag,
      target_commitish:context.sha,name:'JPEGsnoop Modern '+proof.version,draft:true,prerelease:false,
      body:'Стабильный выпуск проверенной 1.8.6.5.9b13. Алгоритмы восстановления и диапазоны сохранены.\n\nAbout: Modern x64 build - 2026 by matedwq.\n\nИзображения: по умолчанию 2048 байт–200 МиБ. Видео: отдельное окно диапазона, по умолчанию 2048 байт–20 ГиБ на часть.\n\nПакет x64 содержит EXE, исходник и скрипты; EXE и исходник также доступны отдельно.\n\nПроверка Windows: https://github.com/'+process.env.GITHUB_REPOSITORY+'/actions/runs/'+proof.validation_run
    })).data;
  }
  const present=await github.paginate(github.rest.repos.listReleaseAssets,{...repository,release_id:release.id,per_page:100});
  for(const asset of proof.assets) {
    const path='release-assets/'+asset.name;
    const data=fs.readFileSync(path);
    if(crypto.createHash('sha256').update(data).digest('hex')!==asset.sha256)throw new Error('Local asset changed: '+asset.name);
    let item=present.find(a=>a.name===asset.name);
    if(!item) {
      item=(await github.rest.repos.uploadReleaseAsset({...repository,release_id:release.id,
        name:asset.name,data,headers:{'content-type':'application/octet-stream','content-length':data.length}})).data;
    }
    if(item.size!==asset.bytes)throw new Error('Uploaded asset size mismatch: '+asset.name);
    if(item.digest) {
      if(item.digest!=='sha256:'+asset.sha256)throw new Error('Uploaded asset digest mismatch: '+asset.name);
    } else {
      const response=await github.rest.repos.getReleaseAsset({...repository,asset_id:item.id,headers:{accept:'application/octet-stream'}});
      const downloaded=Buffer.from(response.data);
      if(crypto.createHash('sha256').update(downloaded).digest('hex')!==asset.sha256)throw new Error('Uploaded bytes differ: '+asset.name);
    }
  }
  const {data:published}=await github.rest.repos.updateRelease({...repository,release_id:release.id,draft:false,prerelease:false,make_latest:'true'});
  fs.writeFileSync('published-release.json',JSON.stringify({id:published.id,url:published.html_url,tag,commit:context.sha,assets:proof.assets},null,2));
  core.setOutput('url',published.html_url);
  core.info('Published verified stable release: '+published.html_url);
};
