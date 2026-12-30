# 来源检查 / Source audit

## 1.7.0 · 2026-12-31

15 个来源包，154 条配置，共 129 个不同入口。逐个请求入口并跟随重定向，121 个返回 HTTP 200，5 个返回 403，1 个返回 502，另有 2 个连接异常。初始组合默认跳过本次返回 403 的网站，可在名单中手动勾选。已保存的选择和现有来源保持不变。

入口可访问不代表采集成功，也不能证明岗位仍开放。招聘平台的采集接口可能与展示网址不同。下表的候选数是新增招聘页按链接和关键词过滤后的结果，尚未去重或检查截止日期。其余入口仅检查响应状态。

HTTP results reflect one check of each distinct landing URL. A collector may use a separate API. Candidate counts cover only the five new hiring pages, before deduplication and deadline checks. A dash means parsing was not tested.

### [ai-astro-pi-labs-watch](../config/source-packs/ai-astro-pi-labs-watch.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [pi-flatiron-cca-watch](https://www.simonsfoundation.org/flatiron/center-for-computational-astrophysics/) | pi_watch | 200 | — |
| [pi-leiden-astro-watch](https://www.universiteitleiden.nl/en/science/astronomy/jobs) | pi_watch | 200 | — |
| [pi-cambridge-ioa-watch](https://www.ast.cam.ac.uk/vacancies) | pi_watch | 200 | — |
| [pi-oxford-physics-watch](https://www.physics.ox.ac.uk/about-us/work-us) | pi_watch | 200 | — |
| [pi-epfl-lastro-watch](https://www.epfl.ch/labs/lastro/) | pi_watch | 200 | — |
| [pi-caltech-astro-watch](https://www.astro.caltech.edu/academics/graduate-program) | pi_watch | 200 | — |
| [pi-swinburne-cas-watch](https://www.swinburne.edu.au/research/centres-groups-clinics/centre-for-astrophysics-supercomputing/) | pi_watch | 200 | — |
| [pi-puc-chile-astro-watch](https://astro.uc.cl/en/) | pi_watch | 200 | — |
| [pi-eso-official-jobs](https://www.eso.org/public/jobs/) | web_list | 200 | — |

### [ai-tech-opportunities](../config/source-packs/ai-tech-opportunities.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [google-gsoc-watch](https://summerofcode.withgoogle.com/) | page_watch | 200 | — |
| [lfx-mentorship-watch](https://mentorship.lfx.linuxfoundation.org/) | page_watch | 200 | — |
| [mlh-global-hackathons](https://mlh.io/seasons/2026/events) | web_list | 200 | — |
| [neurips-conf-watch](https://neurips.cc/) | page_watch | 200 | — |
| [iclr-conf-watch](https://iclr.cc/) | page_watch | 200 | — |
| [icml-conf-watch](https://icml.cc/) | page_watch | 200 | — |
| [cvpr-conf-watch](https://cvpr.thecvf.com/) | page_watch | 200 | — |
| [acl-conf-watch](https://www.aclweb.org/portal/) | page_watch | 200 | — |
| [aaai-conf-watch](https://aaai.org/conference/aaai/) | page_watch | 200 | — |
| [huggingface-events-rss](https://huggingface.co/blog/feed.xml) | rss | 200 | — |
| [huggingface-careers-watch](https://apply.workable.com/huggingface/) | page_watch | 200 | — |
| [kaggle-competitions-blog](https://medium.com/feed/kaggle-blog) | rss | 200 | — |
| [pi-mit-csail-jobs](https://www.csail.mit.edu/about/jobs) | web_list | 403 | — |
| [pi-stanford-hai-watch](https://hai.stanford.edu/about/careers) | pi_watch | 200 | — |
| [cs-ai-flagship-research-programs](https://neurips.cc/) | astro_web | 200 | — |
| [global-we-work-remotely-ai-rss](https://weworkremotely.com/remote-jobs.rss) | rss | 200 | — |
| [kaggle-competitions-watch](https://www.kaggle.com/competitions) | page_watch | 200 | — |
| [yc-apply-venture-watch](https://www.ycombinator.com/apply) | page_watch | 200 | — |

### [americas-mena-expand-pack](../config/source-packs/americas-mena-expand-pack.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [saifr-brazil-watch](https://www.ictp-saifr.org/) | page_watch | 200 | — |
| [weizmann-israel-watch](https://www.weizmann.ac.il/feinberg/admissions) | page_watch | RemoteProtocolError | — |
| [tii-abudhabi-careers](https://www.tii.ae/careers) | page_watch | 200 | — |
| [inspire-south-america-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-middle-east-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [americas-mena-flagship-catalog](https://www.ictp-saifr.org/) | astro_web | 200 | — |

### [astronomy-apac-mena-south](../config/source-packs/astronomy-apac-mena-south.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [anu-rsaa-study](https://rsaa.anu.edu.au/study) | web_list | 200 | — |
| [kaust-vsrp-watch](https://vsrp.kaust.edu.sa/) | page_watch | 200 | — |
| [kaust-admissions-watch](https://admissions.kaust.edu.sa/) | page_watch | 200 | — |
| [nyuad-grad-watch](https://nyuad.nyu.edu/en/academics/graduate.html) | page_watch | 200 | — |
| [oist-phd-watch](https://admissions.oist.jp/apply-phd) | page_watch | 200 | — |
| [oist-internship-watch](https://admissions.oist.jp/apply-research-internship) | page_watch | 200 | — |
| [utokyo-utrip-watch](https://www.s.u-tokyo.ac.jp/en/utrip/) | page_watch | 200 | — |
| [kasi-korea-astro](https://www.kasi.re.kr/eng/index) | page_watch | 200 | — |
| [ibs-korea-careers](https://www.ibs.re.kr/eng/sub04_03.do) | page_watch | 200 | — |
| [noirlab-chile-careers](https://noirlab.edu/public/about/careers/) | page_watch | 200 | — |
| [kaist-intl-grad-watch](https://admission.kaist.ac.kr/intl-graduate/) | page_watch | 200 | — |
| [apac-mena-south-astro-scholarships](https://rsaa.anu.edu.au/study) | astro_web | 200 | — |

### [astronomy-opportunities](../config/source-packs/astronomy-opportunities.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [inspire-astro-phd](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-master](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-summer-fellow](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-conferences](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [eso-astro-meetings-2027](https://www.eso.org/sci/meetings/2027.html) | astro_web | 200 | — |
| [eso-studentships](https://www.eso.org/sci/activities/fellowships-and-studentships.html) | astro_web | 200 | — |
| [astrobetter-career](https://www.astrobetter.com/feed/) | rss | 502 | — |
| [ajo-astro-jobs](https://academicjobsonline.org/ajo?joblst--------rss) | ajo_rss | 200 | — |
| [cfa-astro-programs](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs) | astro_web | 200 | — |
| [stsci-astro-programs](https://www.stsci.edu/opportunities/post-baccalaureate-and-pre-doctoral-programs) | astro_web | 200 | — |

### [china-ai-tech-careers](../config/source-packs/china-ai-tech-careers.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [ospp-china-summer](https://summer-ospp.ac.cn/org/orglist) | page_watch | 200 | — |
| [cn-baai-join-watch](https://www.baai.ac.cn/join-us) | pi_watch | 200 | — |
| [cn-deepseek-careers-watch](https://www.deepseek.com/) | page_watch | 200 | — |
| [cn-bytedance-seed-watch](https://seed.bytedance.com/en/join_us) | page_watch | 200 | — |
| [cn-alibaba-talent-watch](https://talent.alibaba.com/) | page_watch | 200 | — |
| [cn-v2ex-jobs-ai-rss](https://www.v2ex.com/feed/tab/jobs.xml) | rss | 200 | — |
| [cn-moonshot-careers-watch](https://www.moonshot.cn/careers) | page_watch | 200 | — |
| [cn-zhipu-careers-watch](https://www.zhipuai.cn/careers) | page_watch | 200 | — |
| [cn-minimax-careers-watch](https://www.minimaxi.com/careers) | page_watch | 200 | — |
| [cn-shlab-careers-watch](https://www.shlab.org.cn/joinUs) | page_watch | 200 | — |
| [cn-unitree-careers-watch](https://www.unitree.com/careers) | page_watch | 200 | — |
| [cn-miracleplus-venture-watch](https://www.miracleplus.com/apply) | page_watch | 200 | — |
| [cn-ai-labs-hiring-catalog](https://www.baai.ac.cn/join-us) | astro_web | 200 | — |

### [china-astro-physics-research](../config/source-packs/china-astro-physics-research.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [cn-inspire-astro-physics-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [cn-inspire-astro-physics-conf](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [cn-shao-cas-recruit](https://shao.cas.cn/2020Ver/rczp/) | page_watch | 200 | — |
| [cn-ihep-cas-recruit](https://ihep.cas.cn/zszp/) | web_list | 200 | — |
| [cn-tdli-sjtu-careers](https://tdli.sjtu.edu.cn/EN/careers) | web_list | 200 | — |
| [cn-tsinghua-astro-watch](https://astro.tsinghua.edu.cn/) | page_watch | 200 | — |
| [cn-ustc-astro-watch](https://astro.ustc.edu.cn/) | page_watch | 200 | — |
| [cn-nju-astro-watch](https://astronomy.nju.edu.cn/) | page_watch | 200 | — |
| [cn-sciencenet-astro-phys](https://talent.sciencenet.cn/) | web_list | 200 | — |
| [cn-astro-physics-flagship-catalog](https://shao.cas.cn/2020Ver/rczp/) | astro_web | 200 | — |

### [cn-academic-careers](../config/source-packs/cn-academic-careers.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [cn-sysu-careers](https://rcb.sysu.edu.cn/zp) | web_list | 200 | 16 |
| [cn-uestc-careers](https://www.jobs.uestc.edu.cn/index/zpqs.htm) | web_list | 200 | 20 |
| [cn-apm-careers](https://apm.cas.cn/rczp_160450/) | web_list | 200 | 10 |
| [cn-xjtu-careers](https://hr.xjtu.edu.cn/zoxxlbye.jsp?urltype=tree.TreeTempUrl&wbtreeid=1018) | web_list | 200 | 19 |
| [cn-hit-careers](https://rsc.hit.edu.cn/) | web_list | 200 | 3 |

### [europe-four-regions-pack](../config/source-packs/europe-four-regions-pack.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [nordita-stockholm-jobs](https://nordita.org/jobs/) | web_list | 200 | — |
| [aalto-finland-positions](https://www.aalto.fi/en/open-positions) | web_list | 200 | — |
| [uio-norway-astro-vacancies](https://www.mn.uio.no/astro/english/about/vacancies/) | web_list | 200 | — |
| [inspire-eu-north-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [qutech-delft-careers](https://qutech.nl/careers/) | page_watch | 200 | — |
| [inria-france-jobs](https://jobs.inria.fr/public/classic/en/offres) | web_list | 200 | — |
| [kuleuven-belgium-phd](https://www.kuleuven.be/personeel/jobsite/en/phd) | web_list | 200 | — |
| [ista-austria-phd-watch](https://phd.pages.ista.ac.at/) | page_watch | 200 | — |
| [aip-potsdam-jobs](https://www.aip.de/en/career/jobs/) | web_list | 200 | — |
| [eth-zurich-jobs-watch](https://jobs.ethz.ch/site/index) | page_watch | 200 | — |
| [mpg-imprs-germany-watch](https://www.mpg.de/en/imprs) | page_watch | 200 | — |
| [iac-spain-employment](https://www.iac.es/en/employment) | web_list | 200 | — |
| [icfo-spain-jobs](https://jobs.icfo.eu/) | web_list | 403 | — |
| [inspire-eu-south-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [europe-four-regions-flagship-catalog](https://phd.pages.ista.ac.at/) | astro_web | 200 | — |

### [hk-mo-tw-research-careers](../config/source-packs/hk-mo-tw-research-careers.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [hkpfs-official-watch](https://cerg1.ugc.edu.hk/hkpfs/index.html) | page_watch | 200 | — |
| [hkust-pg-scholarships](https://fytgs.hkust.edu.hk/admissions/Admission-to-Hong-Kong-Campus/submitting-an-application/scholarships-and-fees) | page_watch | 200 | — |
| [cuhk-gs-scholarships](https://www.gs.cuhk.edu.hk/admissions/scholarships-fees/scholarships) | page_watch | 200 | — |
| [um-macau-doctoral-watch](https://grs.um.edu.mo/index.php/prospective-student/doctoral-degrees-programmes/) | page_watch | 200 | — |
| [asiaa-taiwan-jobs](https://www.asiaa.sinica.edu.tw/jobopening/ad.php) | web_list | 200 | — |
| [tigp-taiwan-phd-watch](https://tigp.sinica.edu.tw/) | page_watch | 200 | — |
| [inspire-hk-mo-tw-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [hk-mo-tw-flagship-catalog](https://cerg1.ugc.edu.hk/hkpfs/index.html) | astro_web | 200 | — |

### [physics-global-research](../config/source-packs/physics-global-research.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [inspire-physics-phd](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-master](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-summer-fellow](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-conferences](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [cern-jobs-rss](https://careers.cern/alljobs) | web_list | 200 | — |
| [perimeter-training-list](https://perimeterinstitute.ca/training) | web_list | 200 | — |
| [perimeter-careers-list](https://perimeterinstitute.ca/careers) | web_list | 200 | — |
| [aps-physics-careers](https://careers.aps.org/jobs/) | web_list | 403 | — |
| [iop-physics-world-jobs](https://www.physicsworldjobs.com/) | web_list | 403 | — |
| [global-physics-flagship-programs](https://perimeterinstitute.ca/training) | astro_web | 200 | — |

### [russia-sg-eastasia-pack](../config/source-packs/russia-sg-eastasia-pack.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [nus-cs-phd-watch](https://www.comp.nus.edu.sg/programmes/pg/phdcs/) | page_watch | 200 | — |
| [ntu-sg-scholarships-watch](https://www.ntu.edu.sg/admissions/graduate/financialmatters/scholarships) | page_watch | 200 | — |
| [inspire-ru-sg-jp-kr-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [ru-sg-jp-kr-flagship-catalog](https://www.comp.nus.edu.sg/programmes/pg/phdcs/) | astro_web | 200 | — |
| [jp-jrecin-watch](https://jrecin.jst.go.jp/seek/SeekTop?ln=1) | page_watch | 200 | — |
| [sg-nus-physics-watch](https://www.physics.nus.edu.sg/) | page_watch | 200 | — |

### [tech-science-social-media](../config/source-packs/tech-science-social-media.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [media-nature-careers-rss](https://www.nature.com/naturecareers/jobs/rss/) | web_list | 200 | — |
| [media-hn-whoishiring-rss](https://hnrss.org/whoishiring/jobs) | rss | 200 | — |
| [media-bair-berkeley-rss](https://bair.berkeley.edu/blog/feed.xml) | rss | 200 | — |
| [media-allenai-rss](https://allenai.org/rss.xml) | rss | 200 | — |
| [media-mit-tech-review-rss](https://www.technologyreview.com/feed/) | rss | 200 | — |
| [media-lobsters-rss](https://lobste.rs/rss) | rss | 200 | — |

### [top-ai-companies-ats](../config/source-packs/top-ai-companies-ats.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [ats-anthropic](https://boards.greenhouse.io/anthropic) | greenhouse | 200 | — |
| [ats-openai](https://jobs.ashbyhq.com/openai) | ashby | 200 | — |
| [ats-perplexity](https://jobs.ashbyhq.com/perplexity) | ashby | 200 | — |
| [ats-cohere](https://jobs.ashbyhq.com/cohere) | ashby | 200 | — |
| [ats-scaleai](https://boards.greenhouse.io/scaleai) | greenhouse | ConnectError | — |
| [ats-databricks](https://boards.greenhouse.io/databricks) | greenhouse | 200 | — |
| [ats-cloudflare](https://boards.greenhouse.io/cloudflare) | greenhouse | 200 | — |
| [ats-figma](https://boards.greenhouse.io/figma) | greenhouse | 200 | — |
| [ats-linear](https://jobs.ashbyhq.com/linear) | ashby | 200 | — |
| [ats-stripe](https://boards.greenhouse.io/stripe) | greenhouse | 200 | — |
| [ats-sierra](https://jobs.ashbyhq.com/sierra) | ashby | 200 | — |
| [ats-elevenlabs](https://jobs.ashbyhq.com/elevenlabs) | ashby | 200 | — |
| [ats-harvey](https://jobs.ashbyhq.com/harvey) | ashby | 200 | — |
| [ats-cognition](https://jobs.ashbyhq.com/cognition) | ashby | 200 | — |
| [ats-runway](https://jobs.ashbyhq.com/runway) | ashby | 200 | — |
| [ats-poolside](https://jobs.ashbyhq.com/poolside) | ashby | 200 | — |
| [ats-suno](https://jobs.ashbyhq.com/suno) | ashby | 200 | — |
| [ats-gamma](https://jobs.ashbyhq.com/gamma) | ashby | 200 | — |
| [ats-waymo](https://boards.greenhouse.io/waymo) | greenhouse | 200 | — |

### [uk-ireland-anz-pack](../config/source-packs/uk-ireland-anz-pack.yaml)

| Source | Collector | HTTP | Candidates |
| --- | --- | --- | --- |
| [dias-ireland-vacancies](https://www.dias.ie/vacancies/) | web_list | 200 | — |
| [tcd-ireland-physics-watch](https://www.tcd.ie/physics/research/) | page_watch | 200 | — |
| [inspire-uk-ireland-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [auckland-nz-doctoral-watch](https://www.auckland.ac.nz/en/study/scholarships-and-awards/scholarship-types/postgraduate-scholarships/doctoral-scholarships.html) | page_watch | 200 | — |
| [au-atlassian-careers-watch](https://www.atlassian.com/company/careers/all-jobs) | page_watch | 200 | — |
| [au-canva-careers-watch](https://www.lifeatcanva.com/en/jobs/) | page_watch | 403 | — |
| [uk-ie-anz-flagship-catalog](https://www.dias.ie/vacancies/) | astro_web | 200 | — |

## 1.6.0 · 历史记录 / Previous audit

2026-12-29 · 14 个来源包，132 条配置，107 个不同的入口网址。部分来源共用入口，查询条件不同。另检查了 94 条目录记录中的 83 个额外网址。

| 范围 | 结果 |
| --- | --- |
| 来源入口 | 104 个 HTTP 200。APS Careers、Physics World Jobs 返回 403，建议手动查看。Databricks 入口连接失败，但招聘接口采到 20 条 |
| 目录额外网址 | 60 个 HTTP 200、9 个 404、7 个 403、6 个连接错误、1 个 202 |
| 实际采集 | 22 项抽查中 19 项有结果。CERN 和 Nature Careers 返回网页，改用网页列表后分别得到 16 和 20 条。其余 3 个空结果的订阅有内容，当前关键词未命中 |

12 条配置来自人工整理的目录。新安装的来源包已停用 9 条失效链接。同步时跳过明确早于当天的 ISO 日期，本次有 17 条历史日期，和失效链接有重叠。未标日期、滚动招生、资助与资格均需回到原文核实。已有安装请核对本地来源配置，更新代码不会清空收藏或替换个人配置。

**How to read this audit.** HTTP is the result of one GET request with redirects. It does not prove a position is open. Counts are raw collector output before deduplication or eligibility review. A dash means the collector was not sampled. Disabled entries and expired ISO dates are skipped when collecting the bundled catalogs. Respect site rules and use a manual shortcut for restricted content.


### [ai-astro-pi-labs-watch](../config/source-packs/ai-astro-pi-labs-watch.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [pi-flatiron-cca-watch](https://www.simonsfoundation.org/flatiron/center-for-computational-astrophysics/) | pi_watch | 200 | — |
| [pi-leiden-astro-watch](https://www.universiteitleiden.nl/en/science/astronomy/jobs) | pi_watch | 200 | — |
| [pi-cambridge-ioa-watch](https://www.ast.cam.ac.uk/vacancies) | pi_watch | 200 | — |
| [pi-oxford-physics-watch](https://www.physics.ox.ac.uk/about-us/work-us) | pi_watch | 200 | — |
| [pi-epfl-lastro-watch](https://www.epfl.ch/labs/lastro/) | pi_watch | 200 | — |
| [pi-caltech-astro-watch](https://www.astro.caltech.edu/academics/graduate-program) | pi_watch | 200 | — |
| [pi-swinburne-cas-watch](https://www.swinburne.edu.au/research/centres-groups-clinics/centre-for-astrophysics-supercomputing/) | pi_watch | 200 | — |
| [pi-puc-chile-astro-watch](https://astro.uc.cl/en/) | pi_watch | 200 | — |
| [pi-eso-official-jobs](https://www.eso.org/public/jobs/) | web_list | 200 | — |

### [ai-tech-opportunities](../config/source-packs/ai-tech-opportunities.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [google-gsoc-watch](https://summerofcode.withgoogle.com/) | page_watch | 200 | — |
| [lfx-mentorship-watch](https://mentorship.lfx.linuxfoundation.org/) | page_watch | 200 | — |
| [mlh-global-hackathons](https://mlh.io/seasons/2026/events) | web_list | 200 | — |
| [neurips-conf-watch](https://neurips.cc/) | page_watch | 200 | — |
| [iclr-conf-watch](https://iclr.cc/) | page_watch | 200 | — |
| [icml-conf-watch](https://icml.cc/) | page_watch | 200 | — |
| [cvpr-conf-watch](https://cvpr.thecvf.com/) | page_watch | 200 | — |
| [acl-conf-watch](https://www.aclweb.org/portal/) | page_watch | 200 | — |
| [aaai-conf-watch](https://aaai.org/conference/aaai/) | page_watch | 200 | — |
| [huggingface-events-rss](https://huggingface.co/blog/feed.xml) | rss | 200 | 0 |
| [huggingface-careers-watch](https://apply.workable.com/huggingface/) | page_watch | 200 | — |
| [kaggle-competitions-blog](https://medium.com/feed/kaggle-blog) | rss | 200 | 9 |
| [pi-mit-csail-jobs](https://www.csail.mit.edu/about/jobs) | web_list | 200 | — |
| [pi-stanford-hai-watch](https://hai.stanford.edu/about/careers) | pi_watch | 200 | — |
| [cs-ai-flagship-research-programs](https://neurips.cc/) | astro_web | 200 | — |
| ↳ [google-deepmind-student-researcher](https://deepmind.google/about/careers/) | catalog | 200 | — |
| ↳ [meta-fair-research-intern](https://www.metacareers.com/areas-of-work/Facebook%20AI%20Research/) | disabled | 404 | — |
| ↳ [msr-intern-fellowship](https://www.microsoft.com/en-us/research/careers/) | catalog | 200 | — |
| ↳ [cmu-riss-summer](https://riss.ri.cmu.edu/) | catalog | 200 | — |
| ↳ [eth-zurich-cs-ssrf](https://inf.ethz.ch/studies/summer-research-fellowship.html) | catalog | 200 | — |
| ↳ [epfl-summer-cs](https://summer.epfl.ch/) | catalog | 200 | — |
| ↳ [nvidia-research-intern](https://www.nvidia.com/en-us/research/) | catalog | 200 | — |

### [americas-mena-expand-pack](../config/source-packs/americas-mena-expand-pack.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [saifr-brazil-watch](https://www.ictp-saifr.org/) | page_watch | 200 | — |
| [weizmann-israel-watch](https://www.weizmann.ac.il/feinberg/admissions) | page_watch | 200 | — |
| [tii-abudhabi-careers](https://www.tii.ae/careers) | page_watch | 200 | — |
| [inspire-south-america-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-middle-east-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [americas-mena-flagship-catalog](https://www.ictp-saifr.org/) | astro_web | 200 | — |
| ↳ [na-canada-mila-vector-ai](https://mila.quebec/en/) | catalog | 200 | — |
| ↳ [na-canada-dunlap-iqc-astro-phys](https://www.dunlap.utoronto.ca/) | catalog | 200 | — |
| ↳ [na-usa-fermilab-slac-jpl](https://internships.fnal.gov/) | catalog | 403 | — |
| ↳ [sa-chile-brazil-astro-ai](https://www.das.uchile.cl/) | catalog | ConnectError | — |
| ↳ [me-uae-mbzuai-full-ai](https://mbzuai.ac.ae/) | catalog | 403 | — |
| ↳ [me-g42-qcri-technion-careers](https://www.g42.ai/careers) | catalog | 403 | — |

### [astronomy-apac-mena-south](../config/source-packs/astronomy-apac-mena-south.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [anu-rsaa-study](https://rsaa.anu.edu.au/study) | web_list | 200 | — |
| [kaust-vsrp-watch](https://vsrp.kaust.edu.sa/) | page_watch | 200 | — |
| [kaust-admissions-watch](https://admissions.kaust.edu.sa/) | page_watch | 200 | — |
| [nyuad-grad-watch](https://nyuad.nyu.edu/en/academics/graduate.html) | page_watch | 200 | — |
| [oist-phd-watch](https://admissions.oist.jp/apply-phd) | page_watch | 200 | — |
| [oist-internship-watch](https://admissions.oist.jp/apply-research-internship) | page_watch | 200 | — |
| [utokyo-utrip-watch](https://www.s.u-tokyo.ac.jp/en/utrip/) | page_watch | 200 | — |
| [kasi-korea-astro](https://www.kasi.re.kr/eng/index) | page_watch | 200 | — |
| [ibs-korea-careers](https://www.ibs.re.kr/eng/sub04_03.do) | page_watch | 200 | — |
| [noirlab-chile-careers](https://noirlab.edu/public/about/careers/) | page_watch | 200 | — |
| [kaist-intl-grad-watch](https://admission.kaist.ac.kr/intl-graduate/) | page_watch | 200 | — |
| [apac-mena-south-astro-scholarships](https://rsaa.anu.edu.au/study) | astro_web | 200 | — |
| ↳ [anu-rsaa-phd-scholarship](https://rsaa.anu.edu.au/study/phd-program) | disabled | 404 | — |
| ↳ [csiro-cass-vacation-phd](https://www.csiro.au/en/careers/Scholarships-student-opportunities/Undergraduate-studentships) | catalog | 403 | — |
| ↳ [swinburne-cas-phd](https://www.swinburne.edu.au/research/centres-groups-clinics/centre-for-astrophysics-supercomputing/) | catalog | 200 | — |
| ↳ [icrar-astro-studentship](https://www.icrar.org/careers/) | disabled | 404 | — |
| ↳ [nyuad-astro-global-phd](https://nyuad.nyu.edu/en/academics/graduate/global-phd-student-fellowship.html) | disabled | 404 | — |
| ↳ [nyuad-cass-summer-fellow](https://nyuad.nyu.edu/en/research/faculty-labs-and-projects/center-for-astrophysics-and-space-science.html) | catalog | 200 | — |
| ↳ [kaust-astro-full-fellowship](https://admissions.kaust.edu.sa/) | catalog | 200 | — |
| ↳ [kavli-ipmu-grad-fellow](https://www.ipmu.jp/en/job-opportunities) | catalog | 200 | — |
| ↳ [naoj-sokendai-phd](https://www.nao.ac.jp/en/about-naoj/education/sokendai.html) | disabled | 404 | — |
| ↳ [mext-japan-gov-scholarship](https://www.studyinjapan.go.jp/en/planning/scholarships/mext-scholarships/) | catalog | 200 | — |
| ↳ [gks-korea-gov-scholarship](https://www.studyinkorea.go.kr/ko/main.do) | catalog | 200 | — |
| ↳ [kaist-physics-astro-grad](https://admission.kaist.ac.kr/intl-graduate/) | catalog | 200 | — |
| ↳ [alma-chile-studentship](https://www.almaobservatory.org/en/working-at-alma/) | disabled | 404 | — |
| ↳ [puc-chile-astro-phd](https://astro.uc.cl/en/graduate-program/) | disabled | 404 | — |

### [astronomy-opportunities](../config/source-packs/astronomy-opportunities.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [inspire-astro-phd](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-master](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-summer-fellow](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-astro-conferences](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [eso-astro-meetings-2027](https://www.eso.org/sci/meetings/2027.html) | astro_web | 200 | — |
| [eso-studentships](https://www.eso.org/sci/activities/fellowships-and-studentships.html) | astro_web | 200 | — |
| [astrobetter-career](https://www.astrobetter.com/feed/) | rss | 200 | 10 |
| [ajo-astro-jobs](https://academicjobsonline.org/ajo?joblst--------rss) | ajo_rss | 200 | 31 |
| [cfa-astro-programs](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs) | astro_web | 200 | — |
| ↳ [cfa-predoctoral](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/predoctoral-program) | catalog | 200 | — |
| ↳ [cfa-southampton-masters](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/saouniversity-southampton-astronomy-masters-program) | catalog | 200 | — |
| ↳ [cfa-astro-reu](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/reu-summer-intern-program) | catalog | 200 | — |
| ↳ [cfa-solar-reu](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/heassp-solar-physics-reu-program) | catalog | 200 | — |
| ↳ [cfa-create](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/create) | catalog | 200 | — |
| ↳ [cfa-astroai](https://astroai.cfa.harvard.edu/summer/index.html) | catalog | 200 | — |
| ↳ [cfa-spark](https://www.cfa.harvard.edu/opportunities/graduate-undergraduate-programs/spark) | catalog | 200 | — |
| ↳ [cfa-eht-scholars](https://www.ngeht.org/opportunities) | catalog | 200 | — |
| [stsci-astro-programs](https://www.stsci.edu/opportunities/post-baccalaureate-and-pre-doctoral-programs) | astro_web | 200 | — |
| ↳ [stsci-postbac](https://www.stsci.edu/opportunities/post-baccalaureate-and-pre-doctoral-programs) | catalog | 200 | — |
| ↳ [stsci-predoc](https://www.stsci.edu/opportunities/post-baccalaureate-and-pre-doctoral-programs) | catalog | 200 | — |
| ↳ [stsci-sasp](https://www.stsci.edu/opportunities/space-astronomy-summer-program) | catalog | 200 | — |

### [china-ai-tech-careers](../config/source-packs/china-ai-tech-careers.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [ospp-china-summer](https://summer-ospp.ac.cn/help/) | web_list | 200 | — |
| [cn-baai-join-watch](https://www.baai.ac.cn/join-us) | pi_watch | 200 | — |
| [cn-deepseek-careers-watch](https://www.deepseek.com/) | page_watch | 200 | — |
| [cn-bytedance-seed-watch](https://seed.bytedance.com/en/join_us) | page_watch | 200 | — |
| [cn-alibaba-talent-watch](https://talent.alibaba.com/) | page_watch | 200 | — |
| [cn-v2ex-jobs-ai-rss](https://www.v2ex.com/feed/tab/jobs.xml) | rss | 200 | 33 |
| [cn-gaoxiaojob-cs-ai](https://www.gaoxiaojob.com/) | web_list | 200 | — |
| [cn-ai-labs-hiring-catalog](https://www.baai.ac.cn/join-us) | astro_web | 200 | — |
| ↳ [cn-pjlab-intern-phd](https://www.shlab.org.cn/) | catalog | 200 | — |
| ↳ [cn-pengcheng-lab](https://www.pcl.ac.cn/) | catalog | 200 | — |
| ↳ [cn-zhejiang-lab](https://www.zhejianglab.org/) | catalog | 200 | — |
| ↳ [cn-huawei-noah-genius](https://career.huawei.com/) | catalog | 200 | — |
| ↳ [cn-tencent-rhinobird-hunyuan](https://join.qq.com/) | catalog | 200 | — |
| ↳ [cn-baidu-research-paddle](https://talent.baidu.com/) | catalog | 200 | — |
| ↳ [cn-moonshot-kimi-careers](https://www.moonshot.cn/) | catalog | 200 | — |
| ↳ [cn-zhipu-glm-careers](https://www.zhipuai.cn/) | catalog | 200 | — |
| ↳ [cn-minimax-careers](https://www.minimaxi.com/) | catalog | 200 | — |
| ↳ [cn-stepfun-modelbest-careers](https://www.nowcoder.com/jobs/school/jobs) | catalog | 200 | — |

### [china-astro-physics-research](../config/source-packs/china-astro-physics-research.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [cn-inspire-astro-physics-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [cn-inspire-astro-physics-conf](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [cn-shao-cas-recruit](https://shao.cas.cn/2020Ver/rczp/) | page_watch | 200 | — |
| [cn-ihep-cas-recruit](https://ihep.cas.cn/zszp/) | web_list | 200 | — |
| [cn-tdli-sjtu-careers](https://tdli.sjtu.edu.cn/EN/careers) | web_list | 200 | — |
| [cn-tsinghua-astro-watch](https://astro.tsinghua.edu.cn/) | page_watch | 200 | — |
| [cn-ustc-astro-watch](https://astro.ustc.edu.cn/) | page_watch | 200 | — |
| [cn-nju-astro-watch](https://astronomy.nju.edu.cn/) | page_watch | 200 | — |
| [cn-sciencenet-astro-phys](https://talent.sciencenet.cn/) | web_list | 200 | — |
| [cn-astro-physics-flagship-catalog](https://shao.cas.cn/2020Ver/rczp/) | astro_web | 200 | — |
| ↳ [cn-naoc-summer-camp](https://nao.cas.cn/) | catalog | 200 | — |
| ↳ [cn-pmo-cas-astro](https://www.pmo.cas.cn/) | catalog | ConnectError | — |
| ↳ [cn-kiaa-pku-astro](https://kiaa.pku.edu.cn/) | catalog | 200 | — |
| ↳ [cn-iop-cas-physics](https://www.iop.cas.cn/) | catalog | 200 | — |
| ↳ [cn-itp-cas-physics](https://itp.cas.cn/) | catalog | 200 | — |
| ↳ [cn-westlake-physics-phd](https://science.westlake.edu.cn/) | catalog | 200 | — |
| ↳ [cn-tdli-summer-phd](https://tdli.sjtu.edu.cn/) | catalog | 200 | — |
| ↳ [cn-ustc-physics-quantum](https://physics.ustc.edu.cn/) | catalog | 200 | — |
| ↳ [cn-cas-zhaopin-portal](https://job.cas.cn/) | catalog | ConnectError | — |
| ↳ [cn-th-nju-astro-ra](https://astro.tsinghua.edu.cn/) | catalog | 200 | — |

### [europe-four-regions-pack](../config/source-packs/europe-four-regions-pack.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [nordita-stockholm-jobs](https://nordita.org/jobs/) | web_list | 200 | — |
| [aalto-finland-positions](https://www.aalto.fi/en/open-positions) | web_list | 200 | — |
| [uio-norway-astro-vacancies](https://www.mn.uio.no/astro/english/about/vacancies/) | web_list | 200 | — |
| [inspire-eu-north-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [qutech-delft-careers](https://qutech.nl/careers/) | page_watch | 200 | — |
| [inria-france-jobs](https://jobs.inria.fr/public/classic/en/offres) | web_list | 200 | — |
| [kuleuven-belgium-phd](https://www.kuleuven.be/personeel/jobsite/en/phd) | web_list | 200 | — |
| [ista-austria-phd-watch](https://phd.pages.ista.ac.at/) | page_watch | 200 | — |
| [aip-potsdam-jobs](https://www.aip.de/en/career/jobs/) | web_list | 200 | — |
| [eth-zurich-jobs-watch](https://jobs.ethz.ch/site/index) | page_watch | 200 | — |
| [mpg-imprs-germany-watch](https://www.mpg.de/en/imprs) | page_watch | 200 | — |
| [iac-spain-employment](https://www.iac.es/en/employment) | web_list | 200 | — |
| [icfo-spain-jobs](https://jobs.icfo.eu/) | web_list | 200 | — |
| [inspire-eu-south-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [europe-four-regions-flagship-catalog](https://phd.pages.ista.ac.at/) | astro_web | 200 | — |
| ↳ [eu-north-nbi-dawn-copenhagen](https://nbi.ku.dk/english/) | catalog | 200 | — |
| ↳ [eu-north-kth-aalto-ai-careers](https://ellis.eu/phd-postdoc) | catalog | ReadTimeout | — |
| ↳ [eu-west-france-ai-cnrs-mistral](https://mistral.ai/careers/) | catalog | 200 | — |
| ↳ [eu-west-nl-asml-academictransfer](https://www.academictransfer.com/en/) | catalog | 200 | — |
| ↳ [eu-central-mpi-is-tum-ai-careers](https://imprs.is.mpg.de/) | catalog | 200 | — |
| ↳ [eu-south-bsc-sissa-inaf-ia](https://www.bsc.es/join-us/job-opportunities) | catalog | 200 | — |

### [hk-mo-tw-research-careers](../config/source-packs/hk-mo-tw-research-careers.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [hkpfs-official-watch](https://cerg1.ugc.edu.hk/hkpfs/index.html) | page_watch | 200 | — |
| [hkust-pg-scholarships](https://fytgs.hkust.edu.hk/admissions/Admission-to-Hong-Kong-Campus/submitting-an-application/scholarships-and-fees) | page_watch | 200 | — |
| [cuhk-gs-scholarships](https://www.gs.cuhk.edu.hk/admissions/scholarships-fees/scholarships) | page_watch | 200 | — |
| [um-macau-doctoral-watch](https://grs.um.edu.mo/index.php/prospective-student/doctoral-degrees-programmes/) | page_watch | 200 | — |
| [asiaa-taiwan-jobs](https://www.asiaa.sinica.edu.tw/jobopening/ad.php) | web_list | 200 | — |
| [tigp-taiwan-phd-watch](https://tigp.sinica.edu.tw/) | page_watch | 200 | — |
| [inspire-hk-mo-tw-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [hk-mo-tw-flagship-catalog](https://cerg1.ugc.edu.hk/hkpfs/index.html) | astro_web | 200 | — |
| ↳ [hku-physics-astro-cs-phd](https://www.physics.hku.hk/) | catalog | 200 | — |
| ↳ [hkust-summer-camp-ai-phys](https://fytgs.hkust.edu.hk/) | catalog | 200 | — |
| ↳ [cuhk-mmlab-physics-phd](https://www.phy.cuhk.edu.hk/) | catalog | 200 | — |
| ↳ [cityu-polyu-hk-phd](https://www.cityu.edu.hk/sgs/) | catalog | 200 | — |
| ↳ [hk-tech-ai-careers-hub](https://hk.jobsdb.com/) | catalog | 403 | — |
| ↳ [um-must-macau-astro-ai](https://grs.um.edu.mo/) | catalog | 200 | — |
| ↳ [tw-asiaa-summer-student](https://www.asiaa.sinica.edu.tw/jobopening/ad.php) | catalog | 200 | — |
| ↳ [tw-semiconductor-ai-careers](https://www.104.com.tw/) | catalog | 403 | — |

### [physics-global-research](../config/source-packs/physics-global-research.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [inspire-physics-phd](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-master](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-summer-fellow](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [inspire-physics-conferences](https://inspirehep.net/api/conferences) | inspire_conf | 200 | — |
| [cern-jobs-rss](https://careers.cern/alljobs) | web_list | 200 | 16 |
| [perimeter-training-list](https://perimeterinstitute.ca/training) | web_list | 200 | — |
| [perimeter-careers-list](https://perimeterinstitute.ca/careers) | web_list | 200 | — |
| [aps-physics-careers](https://careers.aps.org/jobs/) | web_list | 403 | — |
| [iop-physics-world-jobs](https://www.physicsworldjobs.com/) | web_list | 403 | — |
| [global-physics-flagship-programs](https://perimeterinstitute.ca/training) | astro_web | 200 | — |
| ↳ [cern-summer-student](https://careers.cern/alljobs) | catalog | 200 | — |
| ↳ [cern-doctoral-student](https://careers.cern/alljobs) | catalog | 200 | — |
| ↳ [perimeter-psi-master](https://perimeterinstitute.ca/training/perimeter-scholars-international) | disabled | 404 | — |
| ↳ [ictp-postgrad-diploma](https://www.ictp.it/opportunity/postgraduate-diploma-programme) | disabled | 404 | — |
| ↳ [mpg-imprs-physics-phd](https://www.mpg.de/en/imprs) | catalog | 200 | — |
| ↳ [desy-summer-student](https://summerstudents.desy.de/) | catalog | 200 | — |
| ↳ [eth-zurich-esop-physics](https://ethz.ch/students/en/studies/financial/scholarships/excellencescholarship.html) | catalog | 200 | — |
| ↳ [epfl-excellence-summer-physics](https://www.epfl.ch/education/international/en/coming-to-epfl/research-internships/) | catalog | 200 | — |

### [russia-sg-eastasia-pack](../config/source-packs/russia-sg-eastasia-pack.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [nus-cs-phd-watch](https://www.comp.nus.edu.sg/programmes/pg/phdcs/) | page_watch | 200 | — |
| [ntu-sg-scholarships-watch](https://www.ntu.edu.sg/admissions/graduate/financialmatters/scholarships) | page_watch | 200 | — |
| [inspire-ru-sg-jp-kr-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [ru-sg-jp-kr-flagship-catalog](https://www.comp.nus.edu.sg/programmes/pg/phdcs/) | astro_web | 200 | — |
| ↳ [sg-astar-singa-phd](https://www.a-star.edu.sg/Scholarships/for-graduate-studies/singapore-international-graduate-award-singa) | catalog | 202 | — |
| ↳ [sg-cqt-quantum-physics](https://www.quantumlah.org/) | catalog | 200 | — |
| ↳ [sg-ai-tech-careers](https://www.mycareersfuture.gov.sg/) | catalog | 200 | — |
| ↳ [ru-skoltech-full-ms-phd](https://www.skoltech.ru/en/) | catalog | 200 | — |
| ↳ [ru-opendoors-gov-scholarship](https://od.globaluni.ru/en/) | catalog | ConnectError | — |
| ↳ [ru-yandex-mipt-ai-careers](https://research.yandex.com/) | catalog | ReadTimeout | — |
| ↳ [jp-riken-aip-phys-astro](https://www.riken.jp/en/careers/) | catalog | 200 | — |
| ↳ [jp-kr-ai-tech-careers](https://jrecin.jst.go.jp/seek/SeekTop?ln=1) | catalog | 200 | — |
| [jp-jrecin-watch](https://jrecin.jst.go.jp/seek/SeekTop?ln=1) | page_watch | 200 | — |
| [sg-nus-physics-watch](https://www.physics.nus.edu.sg/) | page_watch | 200 | — |

### [tech-science-social-media](../config/source-packs/tech-science-social-media.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [media-nature-careers-rss](https://www.nature.com/naturecareers/jobs/rss/) | web_list | 200 | 20 |
| [media-hn-whoishiring-rss](https://hnrss.org/whoishiring/jobs) | rss | 200 | 19 |
| [media-bair-berkeley-rss](https://bair.berkeley.edu/blog/feed.xml) | rss | 200 | 7 |
| [media-allenai-rss](https://allenai.org/rss.xml) | rss | 200 | 0 |
| [media-mit-tech-review-rss](https://www.technologyreview.com/feed/) | rss | 200 | 1 |
| [media-lobsters-rss](https://lobste.rs/rss) | rss | 200 | 0 |

### [top-ai-companies-ats](../config/source-packs/top-ai-companies-ats.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [ats-anthropic](https://boards.greenhouse.io/anthropic) | greenhouse | 200 | 25 |
| [ats-openai](https://jobs.ashbyhq.com/openai) | ashby | 200 | 25 |
| [ats-perplexity](https://jobs.ashbyhq.com/perplexity) | ashby | 200 | 20 |
| [ats-cohere](https://jobs.ashbyhq.com/cohere) | ashby | 200 | 20 |
| [ats-scaleai](https://boards.greenhouse.io/scaleai) | greenhouse | 200 | 20 |
| [ats-databricks](https://boards.greenhouse.io/databricks) | greenhouse | ConnectError | 20 |
| [ats-cloudflare](https://boards.greenhouse.io/cloudflare) | greenhouse | 200 | 20 |
| [ats-figma](https://boards.greenhouse.io/figma) | greenhouse | 200 | 15 |
| [ats-linear](https://jobs.ashbyhq.com/linear) | ashby | 200 | 15 |
| [ats-stripe](https://boards.greenhouse.io/stripe) | greenhouse | 200 | 20 |

### [uk-ireland-anz-pack](../config/source-packs/uk-ireland-anz-pack.yaml)

| Source | Collector | HTTP | Items |
| --- | --- | --- | --- |
| [dias-ireland-vacancies](https://www.dias.ie/vacancies/) | web_list | 200 | — |
| [tcd-ireland-physics-watch](https://www.tcd.ie/physics/research/) | page_watch | 200 | — |
| [inspire-uk-ireland-jobs](https://inspirehep.net/api/jobs) | inspire_jobs | 200 | — |
| [auckland-nz-doctoral-watch](https://www.auckland.ac.nz/en/study/scholarships-and-awards/scholarship-types/postgraduate-scholarships/doctoral-scholarships.html) | page_watch | 200 | — |
| [au-atlassian-careers-watch](https://www.atlassian.com/company/careers/all-jobs) | page_watch | 200 | — |
| [au-canva-careers-watch](https://www.lifeatcanva.com/en/jobs/) | page_watch | 200 | — |
| [uk-ie-anz-flagship-catalog](https://www.dias.ie/vacancies/) | astro_web | 200 | — |
| ↳ [uk-gates-cambridge-clarendon](https://www.gatescambridge.org/) | catalog | 200 | — |
| ↳ [uk-imperial-ucl-edinburgh-ai-phys](https://www.turing.ac.uk/work-turing/studentships) | catalog | 403 | — |
| ↳ [uk-london-ai-quant-careers](https://www.linkedin.com/jobs/search/?location=London%2C%20United%20Kingdom) | catalog | 200 | — |
| ↳ [ie-dublin-tech-research-careers](https://www.linkedin.com/jobs/search/?location=Dublin%2C%20Ireland) | catalog | 200 | — |
| ↳ [au-usyd-unimelb-unsw-ai-phys](https://www.sydney.edu.au/scholarships/) | catalog | 200 | — |
| ↳ [nz-canterbury-vic-astro-phys-ai](https://www.canterbury.ac.nz/study/getting-started/scholarships) | catalog | 200 | — |
