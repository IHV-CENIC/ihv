export const directionTrials = {
  bnorthi360compactgroundlift2k: {
  "bytes": 57358537,
  "label": "i360 · compact patch · ground lift",
  "steps": "2,000",
  "psnr": "",
  "ssim": "",
  "size": "54.7",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-25",
  "splatCreatedAt": "2026-11-25T16:56:02Z",
  "file": "data/experiments/bnorthi360compactgroundlift2k-5dafaf8b0e4afd322e25d883fa1cd462f871651b93179531aec9459f875cc0a4.ply",
  "parameters": "i360 · compact 2k · terrain lift",
  "publication": "experiment",
  "description": "Lifts the centers of 696 selected Gaussians to the fitted terrain. Uses the same camera frame as the compact both-sides preview.",
  "warning": "Terrain lift comparison",
  "cameraFrame": "bnorthi360compactboth2k",
  "overview": {
    "p": [
      1.6833293259143831,
      -1.7259734908118842,
      1.1534321692585947
    ],
    "target": [
      0.2261679470539093,
      0.004405646584928036,
      -0.08515500277280807
    ]
  }
},
  bnorthi360compactdepthcull2k: {
  "bytes": 57185929,
  "label": "i360 · compact patch · below-ground cull",
  "steps": "2,000",
  "psnr": "",
  "ssim": "",
  "size": "54.5",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-25",
  "splatCreatedAt": "2026-11-25T16:35:02Z",
  "file": "data/experiments/bnorthi360compactdepthcull2k-fdd7c534c86d5a262a7b28ffe6caea28809f166a1ec35df9c7413f8378453be2.ply",
  "parameters": "i360 · compact 2k · below-ground export filter",
  "publication": "experiment",
  "description": "Removes 696 visible Gaussians that stay below the local terrain. Uses the same camera frame as the compact both-sides preview.",
  "warning": "Depth-only comparison",
  "cameraFrame": "bnorthi360compactboth2k",
  "overview": {
    "p": [
      1.6833293259143831,
      -1.7259734908118842,
      1.1534321692585947
    ],
    "target": [
      0.2261679470539093,
      0.004405646584928036,
      -0.08515500277280807
    ]
  }
},
  bnorthi360compactleft2k: {
  "bytes": 51394633,
  "label": "i360 · compact patch · left-side control · 2k",
  "steps": "2,000",
  "psnr": "15.33",
  "ssim": "0.325",
  "size": "49.0",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-25",
  "splatCreatedAt": "2026-11-25T08:37:08Z",
  "file": "data/experiments/bnorthi360compactleft2k-805b4a72a809e6cd636fe87548da056c309cde0df5dee891d156e046d33ea296.ply",
  "parameters": "i360 · 63 captures · 17.6 m · 640 px · 2k",
  "publication": "experiment",
  "description": "Uses the same solved 63 camera positions and holds out the right-facing views. Contains 207,230 Gaussians.",
  "warning": "Clip 001 · left-side control for the compact patch",
  "cameraFrame": "bnorthi360compactleft2k",
  "overview": {
    "p": [
      1.6806286782026292,
      -1.7321692682802676,
      1.1883740714192392
    ],
    "target": [
      0.18881849944591522,
      0.03935531899333,
      -0.07966458052396774
    ]
  }
},
  bnorthi360compactboth2k: {
  "bytes": 57358537,
  "label": "i360 · compact patch · both sides · 2k",
  "steps": "2,000",
  "psnr": "15.16",
  "ssim": "0.315",
  "size": "54.7",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-25",
  "splatCreatedAt": "2026-11-25T08:01:53Z",
  "file": "data/experiments/bnorthi360compactboth2k-103a6f37d39ab49b806a301976396d89f516b4ef9433045455eeb1739d7b2c3d.ply",
  "parameters": "i360 · 63 captures · 17.6 m · 640 px · 2k",
  "publication": "experiment",
  "description": "A shorter solve recovers the walking path and adds supported right-side sections. Contains 231,278 Gaussians.",
  "warning": "Clip 001 · 3 of 6 held-out right-facing views passed",
  "cameraFrame": "bnorthi360compactboth2k",
  "overview": {
    "p": [
      1.6833293259143831,
      -1.7259734908118842,
      1.1534321692585947
    ],
    "target": [
      0.2261679470539093,
      0.004405646584928036,
      -0.08515500277280807
    ]
  }
},
  bnorthi360rowcadence2k: {
  "bytes": 27938049,
  "label": "i360 · extended row · densification retry · 2k",
  "steps": "2,000",
  "psnr": "13.85",
  "ssim": "0.385",
  "size": "26.6",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-24",
  "splatCreatedAt": "2026-11-25T03:02:09Z",
  "file": "data/experiments/bnorthi360rowcadence2k-b49b1c12d7f863656553bf0bee6cf512ff597ce2913d88f1a588f19fba92d3be.ply",
  "parameters": "i360 · 222 captures · 379-step reset holdoff · 2k",
  "publication": "experiment",
  "description": "Uses the extended row and a shorter pause in densification after opacity resets. Contains 112,647 Gaussians.",
  "warning": "Clip 001 · compare with the extended row 2k experiment",
  "cameraFrame": "bnorthi360rowcadence2k",
  "overview": {
    "p": [
      4.616505351662636,
      -5.171130593121052,
      3.740294019393623
    ],
    "target": [
      0.19938232004642487,
      0.0742030069231987,
      -0.014260557480156422
    ]
  }
},
  bnorthi360rowunion2k: {
  "bytes": 8637944,
  "label": "i360 · extended row · 2k",
  "steps": "2,000",
  "psnr": "14.07",
  "ssim": "0.391",
  "size": "8.2",
  "block": "B North",
  "captureDate": "2026-07-13",
  "splatDate": "2026-11-24",
  "splatCreatedAt": "2026-11-25T01:18:48Z",
  "file": "data/experiments/bnorthi360rowunion2k-c0ef3c2e134cfe9d4703c71abbd627f6914d04debba1b439f747e763c11c6d73.ply",
  "parameters": "i360 · 222 captures · same-row extension · 2k",
  "publication": "experiment",
  "description": "The original row and its continuous extension cover 61.5 m. Contains 34,824 Gaussians.",
  "warning": "Visual review failed · sparse row and blurred floaters",
  "cameraFrame": "bnorthi360rowunion2k",
  "overview": {
    "p": [
      3.8298723042011265,
      -4.248434311151504,
      3.088126909020357
    ],
    "target": [
      0.19530823826789856,
      0.06761051714420319,
      -0.0012525470228865743
    ]
  }
},
  puncappedmatch4k: {
  "bytes": 37259129,
  "label": "Drone · uncapped 2 fps · matched patch",
  "parameters": "2 fps uncapped · x004-y018 · 4k",
  "description": "First 4,000-step patch from the uncapped 2 fps reconstruction. This is core x004-y018 with its training context. Four held-out frames match the published flight's source JPEGs. Clip 0008 places the patch in the published P viewer frame.",
  "steps": "4,000",
  "size": "35.5",
  "psnr": "14.29",
  "ssim": "0.264",
  "warning": "One comparison patch · candidate alignment from clip 0008",
  "block": "P",
  "captureDate": "2026-07-24",
  "splatDate": "2026-11-24",
  "splatCreatedAt": "2026-11-24T23:19:38Z",
  "file": "data/experiments/puncappedmatch4k-99ba79c1fe9b3150294cac0a09238357b68e902fadd24424c7a1401df07e36ed.ply",
  "publication": "experiment",
  "transform": [
    0.014437151809746312,
    0.2062364764590754,
    -0.05880757091183665,
    0.0,
    -0.2142858665247737,
    0.0115182732583133,
    -0.012212533981611165,
    0.0,
    -0.008566517408810273,
    0.059448222286331724,
    0.20638016223009414,
    0.0,
    -0.4718674135305463,
    0.1313380460729106,
    0.11136670638740592,
    1.0
  ],
  "overview": {
    "target": [
      -0.538978412992123,
      0.1937047844890875,
      0.051466607508529105
    ],
    "p": [
      -0.31618118581046584,
      -0.07860293762182685,
      0.3113967058871292
    ]
  },
  "closeInspection": true
},
  bnorthi360wide8k: {
    "bytes": 32545641,
    "label": "i360 · wider left-side · 8k",
    "steps": "8,000",
    "psnr": "17.86",
    "ssim": "0.420",
    "size": "31.0",
    "block": "B North",
    "captureDate": "2026-07-13",
    "splatDate": "2026-11-24",
    "splatCreatedAt": "2026-11-24T17:00:04Z",
    "file": "data/experiments/bnorthi360wide8k-865cdbfad553740c986f787fb54537f2bd922b052db83d12070385281fbdf0ef.ply",
    "parameters": "i360 · 120 captures · +80 left views · 8k",
    "publication": "experiment",
    "description": "Continues the wider 4k checkpoint with the same camera views and growth cutoff. Contains 131,226 Gaussians.",
    "warning": "Clip 001 · matched 4k and 8k training comparison",
    "cameraFrame": "bnorthi360wide4k",
    "overview": {
      "p": [
        -0.8602492029379518,
        0.4094524710630507,
        0.6426666682572136
      ],
      "target": [
        -0.677712630378637,
        0.31383860931520935,
        0.5011096547554698
      ]
    },
    "reviewViews": [
      {
        "label": "Walking height",
        "p": [
          -0.22142844816480875,
          -0.1259125263003872,
          0.022809107096834424
        ],
        "f": [
          0.8461647161070447,
          0.4622764295791745,
          -0.2651523274565267
        ]
      },
      {
        "label": "Above vines",
        "p": [
          -0.3207028624088077,
          0.06731661246977798,
          0.14681181310107586
        ],
        "f": [
          0.857756468690047,
          -0.2728760421793007,
          -0.4356517857159784
        ]
      },
      {
        "label": "Drone pullback",
        "p": [
          -0.8602492029379518,
          0.4094524710630507,
          0.6426666682572136
        ],
        "f": [
          0.730146290237259,
          -0.38245544699136536,
          -0.5662280540069756
        ]
      }
    ],
    "reviewUp": [
      0.11090996636867345,
      -0.016267210556678957,
      0.9936973163543313
    ],
    "skyBackdrop": "./bnorth-0713-sky-v1.jpg",
    "skyBackdropRotation": [
      1.5866031037194965,
      0.11121963708371359,
      -0.004156076729090466
    ]
  },
  bnorthi360wide4k: {
    "bytes": 33410417,
    "label": "i360 · wider left-side coverage",
    "steps": "4,000",
    "psnr": "17.13",
    "ssim": "0.410",
    "size": "31.9",
    "block": "B North",
    "captureDate": "2026-07-13",
    "splatDate": "2026-11-23",
    "splatCreatedAt": "2026-11-24T03:07:47Z",
    "file": "data/experiments/bnorthi360wide4k-d835c778d58af6568dba706fe0bc7b0218f1513de9102d8c7b87d0aa915c6078.ply",
    "parameters": "i360 · 120 captures · +80 left views · 4k",
    "publication": "experiment",
    "description": "The fixed-pose extension adds the independently supported left-facing views to the original 120-capture walk. Contains 134,713 Gaussians.",
    "warning": "Clip 001 · matched viewpoints for the coverage comparison",
    "cameraFrame": "bnorthi360wide4k",
    "overview": {
      "p": [
        -0.8602492029379518,
        0.4094524710630507,
        0.6426666682572136
      ],
      "target": [
        -0.677712630378637,
        0.31383860931520935,
        0.5011096547554698
      ]
    },
    "reviewViews": [
      {
        "label": "Walking height",
        "p": [
          -0.22142844816480875,
          -0.1259125263003872,
          0.022809107096834424
        ],
        "f": [
          0.8461647161070447,
          0.4622764295791745,
          -0.2651523274565267
        ]
      },
      {
        "label": "Above vines",
        "p": [
          -0.3207028624088077,
          0.06731661246977798,
          0.14681181310107586
        ],
        "f": [
          0.857756468690047,
          -0.2728760421793007,
          -0.4356517857159784
        ]
      },
      {
        "label": "Drone pullback",
        "p": [
          -0.8602492029379518,
          0.4094524710630507,
          0.6426666682572136
        ],
        "f": [
          0.730146290237259,
          -0.38245544699136536,
          -0.5662280540069756
        ]
      }
    ],
    "skyBackdrop": "./bnorth-0713-sky-v1.jpg",
    "skyBackdropRotation": [
      1.5866031037194965,
      0.11121963708371359,
      -0.004156076729090466
    ],
    "reviewUp": [
      0.11090996636867345,
      -0.016267210556678957,
      0.9936973163543313
    ]
  },
  bnorthi360dense4k: {
    "skyBackdrop": "./bnorth-0713-sky-v1.jpg",
    "reviewViews": [{"label":"Walking height","p":[-0.20399296663956037,-0.11760992088272788,0.011470675194500892],"f":[0.8684494201917078,0.46304688721186565,-0.17715299831526513]},{"label":"Above vines","p":[-0.32536686437758844,0.0909626452459151,0.1283913684333055],"f":[0.9019297353583696,-0.27461180121267564,-0.3333333333333332]},{"label":"Drone pullback","p":[-0.960697340029997,0.46261394773082654,0.5864835950763535],"f":[0.7900544216052955,-0.38698107999079073,-0.4754573110501963]}],
    "bytes": 33019569,
    "label": "i360 · denser 120 captures",
    "steps": "4,000",
    "psnr": "17.51",
    "ssim": "0.431",
    "size": "31.5",
    "block": "B North",
    "captureDate": "2026-07-13",
    "splatDate": "2026-11-23",
    "splatCreatedAt": "2026-11-23T23:59:37Z",
    "file": "data/experiments/bnorthi360dense4k-facbf3f31c454206e9c3b39abe446cf256f589923a0e7f84a9f6dbbcd0b53181.ply",
    "parameters": "i360 · 120 captures · extended densification · 4k",
    "publication": "experiment",
    "description": "The 120-capture checkpoint continued through four more densification passes. Contains 133,137 Gaussians.",
    "warning": "Clip 001 · 4,000-step texture preview",
    "cameraFrame": "bnorthi360full2k",
    "overview": {
      "p": [
        1.409032252430916,
        -1.7256755616515873,
        1.2598068896960468
      ],
      "target": [
        -0.07016162574291229,
        0.030867168679833412,
        0.0024920932482928038
      ]
    }
  },
  bnorthi360refine2k: {
    "bytes": 24896329,
    "label": "i360 · matched densification cadence",
    "steps": "2,000",
    "psnr": "11.70",
    "ssim": "0.347",
    "size": "23.7",
    "block": "B North",
    "captureDate": "2026-07-13",
    "splatDate": "2026-11-23",
    "splatCreatedAt": "2026-11-23T23:29:10Z",
    "file": "data/experiments/bnorthi360refine2k-1d396a0c43135828d6e06b93e7e96129d9622fb30b920e01b535ea14c4e7ce3b.ply",
    "parameters": "i360 · 120 captures · matched densification · 2k",
    "publication": "experiment",
    "description": "The full 120-capture solve uses the same densification windows as the 99-capture preview. Contains 100,382 Gaussians.",
    "warning": "Clip 001 · 2,000-step texture preview",
    "cameraFrame": "bnorthi360full2k",
    "overview": {
      "p": [
        1.6625555455684662,
        -1.548607513308525,
        1.2985642090439797
      ],
      "target": [
        0.21209344267845154,
        0.1738162338733673,
        0.0656714215874672
      ]
    }
  },
  bnorthi360full2k: {
    bytes: 7298992,
    label: "i360 · stitched 120 captures",
    steps: "2,000",
    psnr: "10.97",
    ssim: "0.342",
    size: "7.0",
    block: "B North",
    captureDate: "2026-07-13",
    splatDate: "2026-11-23",
    splatCreatedAt: "2026-11-23T21:00:41Z",
    file: "data/experiments/bnorthi360full2k-5221cfde94b6834ad4d77eb944ef227c9c0db4f346b13d8ae9a294a7d69ec98a.ply",
    parameters: "i360 · 120 captures · two views · 2k",
    publication: "experiment",
    description: "Full walk with the longer opening COLMAP solve. The preview contains 29,425 Gaussians.",
    warning: "Clip 001 · 2,000-step texture preview",
    cameraFrame: "bnorthi360full2k",
    overview: {
      p: [1.4357517637312414, -1.707244949787855, 1.3109138840436936],
      target: [-0.050567444413900375, 0.057759109884500504, 0.04754255712032318],
    },
  },
  bnorthi360stitched2k: {
    bytes: 22283400,
    label: "i360 · stitched 99 captures",
    steps: "2,000",
    psnr: "11.66",
    ssim: "0.354",
    size: "21.3",
    block: "B North",
    captureDate: "2026-07-13",
    splatDate: "2026-11-23",
    splatCreatedAt: "2026-11-23T17:59:53Z",
    file: "data/experiments/bnorthi360stitched2k-7ce35b67fc38ada17aae65d41361747c1fe3cb58d746993df14d2b223e07d599.ply",
    parameters: "i360 · 99 captures · two views · 2k",
    publication: "experiment",
    description: "Four overlapping COLMAP sections stitched before training. The preview contains 89,846 Gaussians.",
    warning: "Clip 001 · 2,000-step texture preview",
    cameraFrame: "bnorthi360stitched2k",
    overview: {
      p: [1.807922524213791, -1.5400465011596678, 1.3288269785046578],
      target: [0.32614585757255554, 0.219563290476799, 0.0693168118596077],
    },
  },
  bnorthi3602k: {
    bytes: 15234744,
    label: "i360 · clip 001 preview",
    steps: "2,000",
    psnr: "15.73",
    ssim: "0.336",
    size: "14.5",
    block: "B North",
    captureDate: "2026-07-13",
    splatDate: "2026-11-21",
    splatCreatedAt: "2026-11-21T15:48:15Z",
    file: "data/experiments/bnorthi3602k-b2d5b313d26d36279695a2e4a2d7055d16aaacabab38cae13bf34115bea1b789.ply",
    parameters: "i360 · 30-second pilot · 2k",
    publication: "experiment",
    description: "Standalone ground-camera pilot with 318 training views, 25 evaluation views, and 61,424 Gaussians. The held-out renders show soft detail.",
    warning: "Clip 001 · preliminary geometry and texture",
    cameraFrame: "bnorth-jul13-i360-001",
    overview: { p: [0.85, -1.15, 0.7], target: [-0.046, 0.008, -0.07] },
    reviewViews: [
      { label: "Along row", p: [0.15, -0.55, 0.13], f: [-0.784, 2.232, -0.8] },
      { label: "Opposite end", p: [-0.22, 0.61, 0.15], f: [0.696, -2.408, -0.88] },
      { label: "From above", p: [0.08, 0.24, 0.95], f: [-0.504, -0.928, -4.08] },
    ],
  },
  baseline: {
    bytes: 239348873,
    label: "Drone baseline",
    steps: "20,000",
    psnr: "10.09",
    ssim: "0.111",
    size: "228",
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-14",
    splatCreatedAt: "2026-11-14T20:37:06Z",
    file: "data/experiments/baseline-3f5d569b7a91c154a3abcb96ecd117d93c95bc61d863e4802a87a052e2a03306.ply",
    parameters: "Drone baseline · 20k",
    publication: "experiment",
  },
  alpha005: {
    bytes: 475402714,
    label: "Drone · lower opacity culling",
    steps: "20,000",
    psnr: "10.28",
    ssim: "0.113",
    size: "453",
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-15",
    splatCreatedAt: "2026-11-15T17:29:55Z",
    file: "data/experiments/alpha005-8ce918e0d84023b4ffb357ee7e5ff8f6cade52f6ad9c0f0b909d28c1f1fa2c05.ply",
    parameters: "Opacity culling 0.005 · 20k",
    publication: "experiment",
  },
  fixedpose5k: {
    bytes: 540519578,
    label: "Drone · fixed camera poses",
    steps: "5,001",
    psnr: "10.30",
    ssim: "0.118",
    size: "515",
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-15",
    splatCreatedAt: "2026-11-15T17:27:23Z",
    file: "data/experiments/fixedpose5k-0b3c0b1de975e6f911c9093fb9a17516003ca01f37999afdae16e461ba227b57.ply",
    parameters: "Fixed camera poses · 5k",
    publication: "experiment",
  },
  parallel3k: {
    bytes: 1160978130,
    label: "Drone · parallel · checkpoint 3000",
    steps: "3000",
    psnr: null,
    ssim: null,
    size: "1107",
    description:
      "Row-parallel subset with shared starting camera poses. Checkpoint preview from an interrupted 20k run.",
    warning: "Incomplete training · checkpoint preview · quality needs review",
    transform: [
      0.9714664407057002, -0.0681720311467938, -0.2178639602425877, 0, 0.05187626862611501,
      0.993400039321001, -0.07952691285737729, 0, 0.22230831633453144, 0.06609272271457461,
      0.9706029205470347, 0, 0.024299801847041017, 0.0065564923654679585, -0.00903922033800808,
      1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T08:41:00Z",
    file: "data/experiments/parallel3k-605471426fa292d9c1830c0d3d157b9ce37928c7221caa20781d3dab17304a5d.ply",
    parameters: "Parallel · 3k preview",
    publication: "experiment",
  },
  perpendicular2k: {
    bytes: 682025402,
    label: "Drone · perpendicular · checkpoint 2000",
    steps: "2000",
    psnr: null,
    ssim: null,
    size: "650",
    description:
      "Row-perpendicular subset with shared starting camera poses. Checkpoint preview from an interrupted 20k run.",
    warning: "Incomplete training · checkpoint preview · quality needs review",
    transform: [
      0.9631909532514762, 0.019344660400768793, 0.07316828972147632, 0, -0.021008805844045214,
      0.9656976341915879, 0.021244067419035395, 0, -0.07270793794659061, -0.022769795726864606,
      0.9631509346322866, 0, -0.015699994092435367, -0.003111059282193677, 0.00491119601055353,
      1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T08:53:57Z",
    file: "data/experiments/perpendicular2k-70c5e6b133ff5104b1461829d352e1ff77689beb6a41baf52c4d03aa8bee3397.ply",
    parameters: "Perpendicular · 2k preview",
    publication: "experiment",
  },
  parallel23k: {
    bytes: 744230746,
    label: "Drone · parallel · 23,001 steps",
    steps: "23,001",
    psnr: "8.64",
    ssim: "0.108",
    size: "710",
    description:
      "Row-parallel subset with shared starting camera poses. Completed native training; original resolution and opacity culling 0.005.",
    warning: "Evaluation complete · visual quality needs review · exceeds intended 20k target",
    transform: [
      0.9714664407057002, -0.0681720311467938, -0.2178639602425877, 0, 0.051876268626114996,
      0.9934000393210007, -0.07952691285737729, 0, 0.22230831633453146, 0.06609272271457471,
      0.9706029205470347, 0, 0.02429980198598604, 0.0065564924067766026, -0.009039219731371062,
      1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T10:40:53Z",
    file: "data/experiments/parallel23k-7c12886b1b0b1db9f6c6f43debbfe8451400a8b1d9e11384d115de7ded6c0dd5.ply",
    parameters: "Parallel · 23k trained",
    publication: "experiment",
  },
  perpendicular20k: {
    bytes: 516060330,
    label: "Drone · perpendicular · 20,000 steps",
    steps: "20,000",
    psnr: "9.84",
    ssim: "0.104",
    size: "492",
    description:
      "Row-perpendicular subset with shared starting camera poses. Completed native training; original resolution and opacity culling 0.005.",
    warning: "Evaluation complete · visual quality needs review",
    transform: [
      0.9631909532514762, 0.019344660400768755, 0.07316828972147633, 0, -0.021008805844045218,
      0.965697634191588, 0.02124406741903546, 0, -0.07270793794659064, -0.02276979572686483,
      0.9631509346322866, 0, -0.015699994104169723, -0.0031110592858685023,
      0.004911196165996729, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T11:15:51Z",
    file: "data/experiments/perpendicular20k-ca746dd710b056faeae51d188c26598cc2f5986295417a59262653ce11b72d4c.ply",
    parameters: "Perpendicular · 20k trained",
    publication: "experiment",
  },
  fastrefine2k: {
    bytes: 40012425,
    label: "Fast Refine · 2,000 steps",
    steps: "2,000",
    psnr: "13.83",
    ssim: "0.226",
    size: "38",
    description:
      "Fixed 36-view patch with 32 training and four held-out views. Half resolution, identical seed and schedule, opacity culling 0.005. Known suspect SfM points retained. Variant: fast-refine",
    warning: "Fast diagnostic · evaluation complete · visual quality needs review",
    overview: {
      p: [0.38204655049654573, -0.22124061723547714, 0.20339222746399432],
      target: [0.13204655049654573, 0.12875938276452284, -0.1166077725360057],
    },
    transform: [
      0.5388690013529522, -0.0030826659323040517, -0.020661690958196616, 0,
      0.0019112997036799112, 0.5384082654114137, -0.030481127244496614, 0,
      0.020802771712536722, 0.03038502076773672, 0.5380150651157221, 0, 0.2036314380278348,
      0.09056916783821906, -0.042402735168482406, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T19:16:21Z",
    file: "data/experiments/fastrefine2k-e46d664d10347be47021f4409a82101128ef121f0bcc57139011dad0aa34f3fa.ply",
    parameters: "Refine · fast 2k",
    reviewViews: [
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  fastfixed2k: {
    bytes: 42829209,
    label: "Fast Fixed · 2,000 steps",
    steps: "2,000",
    psnr: "14.50",
    ssim: "0.305",
    size: "41",
    description:
      "Fixed 36-view patch with 32 training and four held-out views. Half resolution, identical seed and schedule, opacity culling 0.005. Known suspect SfM points retained. Variant: fast-fixed",
    warning: "Fast diagnostic · evaluation complete · visual quality needs review",
    overview: {
      p: [0.38204655049654573, -0.22124061723547714, 0.20339222746399432],
      target: [0.13204655049654573, 0.12875938276452284, -0.1166077725360057],
    },
    transform: [
      0.5388690013529522, -0.0030826659323040517, -0.020661690958196616, 0,
      0.0019112997036799112, 0.5384082654114137, -0.030481127244496614, 0,
      0.020802771712536722, 0.03038502076773672, 0.5380150651157221, 0, 0.2036314380278348,
      0.09056916783821906, -0.042402735168482406, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T19:21:18Z",
    file: "data/experiments/fastfixed2k-0fd4c27974b7b3f7b27f1fd1ece78497e7a85e52e8217210d48ac6965c03c256.ply",
    parameters: "Fixed · fast 2k",
    reviewViews: [
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  fastfixedreg2k: {
    bytes: 42591129,
    label: "Fast Fixed Reg · 2,000 steps",
    steps: "2,000",
    psnr: "14.35",
    ssim: "0.302",
    size: "41",
    description:
      "Fixed 36-view patch with 32 training and four held-out views. Half resolution, identical seed and schedule, opacity culling 0.005. Known suspect SfM points retained. Variant: fast-fixed-reg",
    warning: "Fast diagnostic · evaluation complete · visual quality needs review",
    overview: {
      p: [0.38204655049654573, -0.22124061723547714, 0.20339222746399432],
      target: [0.13204655049654573, 0.12875938276452284, -0.1166077725360057],
    },
    transform: [
      0.5388690013529522, -0.0030826659323040517, -0.020661690958196616, 0,
      0.0019112997036799112, 0.5384082654114137, -0.030481127244496614, 0,
      0.020802771712536722, 0.03038502076773672, 0.5380150651157221, 0, 0.2036314380278348,
      0.09056916783821906, -0.042402735168482406, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T19:26:05Z",
    file: "data/experiments/fastfixedreg2k-63f5b6200398295cb36aa27ba9f61db2030ec2194c09bf4c9a7ad62d7212be4b.ply",
    parameters: "Fixed Reg · fast 2k",
    reviewViews: [
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  fastrefinereg2k: {
    bytes: 39988121,
    label: "Fast Refine Reg · 2,000 steps",
    steps: "2,000",
    psnr: "13.69",
    ssim: "0.232",
    size: "38",
    description:
      "Fixed 36-view patch with 32 training and four held-out views. Half resolution, identical seed and schedule, opacity culling 0.005. Known suspect SfM points retained. Variant: fast-refine-reg",
    warning: "Fast diagnostic · evaluation complete · visual quality needs review",
    overview: {
      p: [0.38204655049654573, -0.22124061723547714, 0.20339222746399432],
      target: [0.13204655049654573, 0.12875938276452284, -0.1166077725360057],
    },
    transform: [
      0.5388690013529522, -0.0030826659323040517, -0.020661690958196616, 0,
      0.0019112997036799112, 0.5384082654114137, -0.030481127244496614, 0,
      0.020802771712536722, 0.03038502076773672, 0.5380150651157221, 0, 0.2036314380278348,
      0.09056916783821906, -0.042402735168482406, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-18T19:31:07Z",
    file: "data/experiments/fastrefinereg2k-fcfc8c3e3e5df864753adb5dad4532de9791496d87bbeed248612b905dbd47ca.ply",
    parameters: "Refine Reg · fast 2k",
    reviewViews: [
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [0.7377610206604004, 0.10936636477708817, -0.1617792844772339],
        f: [0.6889770030975342, 0.03249917924404144, -0.724054217338562],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  fastarea2fixed4k: {
    bytes: 70241641,
    label: "Fast Area2 Fixed · 4,000 steps",
    steps: "4,000",
    psnr: "14.46",
    ssim: "0.311",
    size: "67",
    description:
      "Area-scaled patch, 64 training views and the same four held-out views. Original SfM, fixed cameras, no scale regularization, half resolution. Training and refinement phases scale with the training-view count; no height filtering.",
    warning: "Fast diagnostic · evaluation complete · visual quality needs review",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.5044926363952064, 0.01284509072766991, 0.030058424340541935, 0, -0.011659157105240603,
      0.5050151354218355, -0.020127543175204394, 0, -0.03053799429399618, 0.01939220288819937,
      0.5042546054899736, 0, 0.22713055954677291, 0.0534115906730733, -0.04229625067450081, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T00:45:12Z",
    file: "data/experiments/fastarea2fixed4k-338f0f7d2e6b7176d4aefab247847fd89669582a3c076e16d52954aff8d42491.ply",
    parameters: "Area2 Fixed · fast 4k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [-0.06709927320480347, 0.11450664699077606, 0.0113686453551054],
        f: [0.6831163763999939, 0.11891692876815796, -0.7205628752708435],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  qualityfull4k: {
    bytes: 70017945,
    label: "Full resolution · same patch · 4,000 steps",
    steps: "4,000",
    psnr: "14.62",
    ssim: "0.304",
    size: "67",
    description:
      "Same accepted 68-view patch, source SfM, 64 training views and four held-out views. Native full-resolution images; fixed cameras; identical 4k training/refinement budget. Viewer image scores use the original half-resolution evaluation cache for direct comparison. No area growth or height filtering.",
    warning:
      "Matched half-resolution evaluation complete · higher-resolution result needs visual review",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.5044926363952064, 0.01284509072766991, 0.030058424340541935, 0, -0.011659157105240603,
      0.5050151354218355, -0.020127543175204394, 0, -0.03053799429399618, 0.01939220288819937,
      0.5042546054899736, 0, 0.22713055954677291, 0.0534115906730733, -0.04229625067450081, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T01:44:21Z",
    file: "data/experiments/qualityfull4k-7cef50d91332ae22420dfa4af30b848786adf9ec103f1ecce90d6d15871d13a4.ply",
    parameters: "Full resolution · 4k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [-0.06709927320480347, 0.11450664699077606, 0.0113686453551054],
        f: [0.6831163763999939, 0.11891692876815796, -0.7205628752708435],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  qualityfull8k: {
    bytes: 69444817,
    label: "Full resolution · same patch · 8,000 steps",
    steps: "8,000",
    psnr: "14.64",
    ssim: "0.331",
    size: "66",
    description:
      "Same accepted 68-view patch and original SfM. Continue the full-resolution 4k checkpoint with optimizer state to 8k total steps; no new area or split growth. Fixed cameras. Image scores use the original half-resolution evaluation cache. No height filtering.",
    warning:
      "Matched half-resolution evaluation complete · higher-resolution result needs visual review",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.5044926363952064, 0.01284509072766991, 0.030058424340541935, 0, -0.011659157105240603,
      0.5050151354218355, -0.020127543175204394, 0, -0.03053799429399618, 0.01939220288819937,
      0.5042546054899736, 0, 0.22713055954677291, 0.0534115906730733, -0.04229625067450081, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T01:54:30Z",
    file: "data/experiments/qualityfull8k-f5c8898cb07206756a85ae31c08b1d5f2da0d6db38560457eeb99e8c5c0a7251.ply",
    parameters: "Full resolution · 8k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Parallel held out",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Perpendicular held out",
      },
      {
        p: [-0.06709927320480347, 0.11450664699077606, 0.0113686453551054],
        f: [0.6831163763999939, 0.11891692876815796, -0.7205628752708435],
        label: "Known bad track",
      },
    ],
    publication: "experiment",
  },
  corrected0804k: {
    bytes: 33314441,
    label: "Corrected geometry 0.80 · full resolution · 4k",
    steps: "4,000",
    psnr: "13.57",
    ssim: "0.240",
    size: "32",
    description:
      "Rebuilt matching geometry; 64 supported training views and four held-out views. Seeds require three independent training cameras and a two-degree triangulation angle. Scoped RGB loss masks; fixed cameras; no height filtering. Full-resolution 4,000-step recipe.",
    warning:
      "Scoped native masks · full-frame scores include untrained context · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.37222664492887475, 0.016023316192045826, 0.0355697930448981, 0, -0.013588539105878221,
      0.37312207094974403, -0.025882506371058253, 0, -0.03656922633436428,
      0.024450072266385462, 0.3716712528505808, 0, 0.23086341484159661, 0.05760934740066814,
      -0.04502091133857006, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T05:25:25Z",
    file: "data/experiments/corrected0804k-d76acbbfef82990f035d55b1a1a0aee178b251c2b6a980f44e3de0eaf9c27fdd.ply",
    parameters: "Corrected 0.80 · 4k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  corrected0808k: {
    bytes: 33124473,
    label: "Corrected geometry 0.80 · full resolution · 8k",
    steps: "8,000",
    psnr: "13.46",
    ssim: "0.260",
    size: "32",
    description:
      "Rebuilt matching geometry; 64 supported training views and four held-out views. Seeds require three independent training cameras and a two-degree triangulation angle. Scoped RGB loss masks; fixed cameras; no height filtering. Full-resolution recipe. Continued the accepted 4k checkpoint and optimizer to 8k total.",
    warning:
      "Scoped native masks · full-frame scores include untrained context · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.37222664492887475, 0.016023316192045826, 0.0355697930448981, 0, -0.013588539105878221,
      0.37312207094974403, -0.025882506371058253, 0, -0.03656922633436428,
      0.024450072266385462, 0.3716712528505808, 0, 0.23086341484159661, 0.05760934740066814,
      -0.04502091133857006, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T06:08:29Z",
    file: "data/experiments/corrected0808k-82b355962d7a39d7ca890fca1fd32bcc143edf78ec92337a02449d2ea1fcb512.ply",
    parameters: "Corrected 0.80 · 8k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  corrected0754k: {
    bytes: 31445513,
    label: "Corrected geometry 0.75 · full resolution · 4k",
    steps: "4,000",
    psnr: "13.64",
    ssim: "0.237",
    size: "30",
    description:
      "Rebuilt matching geometry; 64 supported training views and four held-out views. Seeds require three independent training cameras and a two-degree triangulation angle. Scoped RGB loss masks; fixed cameras; no height filtering. Full-resolution recipe. 4,000 total steps.",
    warning:
      "Scoped native masks · full-frame scores include untrained context · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.37222664492887475, 0.016023316192045826, 0.0355697930448981, 0, -0.013588539105878221,
      0.37312207094974403, -0.025882506371058253, 0, -0.03656922633436428,
      0.024450072266385462, 0.3716712528505808, 0, 0.23086341484159661, 0.05760934740066814,
      -0.04502091133857006, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T06:22:27Z",
    file: "data/experiments/corrected0754k-dd76a686fd4a9c23fed63e4a85b4c37bd3a7a7002bdb5168d3b04b5adb031d1a.ply",
    parameters: "Corrected 0.75 · 4k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitcheast0804k: {
    bytes: 27916721,
    label: "Adjacent east · 4k",
    steps: "4,000",
    psnr: "11.80",
    ssim: "0.214",
    size: "27",
    description:
      "Adjacent overlapping patch in the shared corrected reconstruction. Native 4k recipe, supported geometry, fixed cameras and scoped loss masks.",
    warning:
      "Scoped native masks · full-frame scores include untrained context · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.36592088547723284, 0.012159961340966514, -0.010142727903857151, 0,
      -0.014801747641107754, 0.3460178183185169, -0.11916966863803913, 0, 0.005625640975656779,
      0.11946814335700986, 0.3461857141281145, 0, 0.24517723559871274, 0.11688325904040375,
      -0.05735075106860132, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T06:45:26Z",
    file: "data/experiments/stitcheast0804k-0d238d77dcbd14815acc9538ed543ce82056af073db00e377409d67d1773fe68.ply",
    parameters: "Adjacent east · 4k",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.5488247871398926, 0.13047845661640167, -0.11107684671878815],
        f: [-0.7786062359809875, 0.48903077840805054, -0.393218994140625],
        label: "Held-out 2",
      },
      {
        p: [0.2845015525817871, 0.1482221931219101, -0.07267409563064575],
        f: [-0.43381747603416443, 0.7747877836227417, -0.45989805459976196],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitched0804k: {
    bytes: 18698312,
    label: "Stitched pair · corrected 0.80 · 4k each",
    steps: "2 × 4,000",
    psnr: null,
    ssim: null,
    size: "18",
    description:
      "Two adjacent sections trained separately with supported geometry, fixed shared poses and scoped masks. CPU composition preserves Gaussian orientation, size and SH3 color. Each output core has one owner; Gaussian tails are not clipped. No height filter. This is a two-patch pilot, not complete-capture coverage.",
    warning: "Two distinct patches · 50% training overlap · seam review pending",
    overview: {
      p: [0.3885544922798246, -0.12914593315635728, 0.20364914898039188],
      target: [0.13855449227982455, 0.2208540668436427, -0.11635085101960811],
    },
    transform: [
      0.0007084668248782072, 0.010850440086582234, -0.0002577548557571359, 0,
      -0.010635420204802163, 0.0007455557719305578, 0.0021523002900053216, 0,
      0.002164792069798611, 0.00011184542261720136, 0.010658404138336406, 0,
      -1.4901506638007045e-8, 5.219474045678463e-10, 2.4757903123451275e-9, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-18",
    splatCreatedAt: "2026-11-19T06:46:14Z",
    file: "data/experiments/stitched0804k-63a1bdd7d572667b9422c535054bb9a48559d0777f6919a2e4953eb37000917c.ply",
    parameters: "Stitched pair · 4k each",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitched33x4k: {
    bytes: 340690850,
    label: "Stitched 33 patches · corrected 0.80 · 4k each",
    steps: "33 × 4,000",
    psnr: null,
    ssim: null,
    size: "325",
    description:
      "33 completed adjacent patches, each trained separately for 4,000 steps with corrected shared poses and supported geometry. Overlapping training contexts; one owner per output core. CPU composition preserves shape and directional color. This rectangle is a review subset of the full capture.",
    warning: "Contiguous 3 × 11 preview · 51 × 140 m · visual review",
    overview: {
      target: [0.13254295192641968, 0.12878502967467492, -0.11416372854293257],
      p: [1.0806236446947093, -1.1985279402009303, 1.099379558200478],
    },
    transform: [
      0.0007084668248782071, 0.010850440086582234, -0.00025775485575713596, 0,
      -0.010635420204802163, 0.000745555771930558, 0.0021523002900053216, 0,
      0.0021647920697986114, 0.00011184542261720182, 0.010658404138336406, 0,
      -1.4901506638007045e-8, 5.219474045678463e-10, 2.4757903127788083e-9, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T08:32:35Z",
    file: "data/experiments/stitched33x4k-532767ed5e8e5f1b507d01bd3237131133d8d84e411c3e0fc2f4a932032bab7c.ply",
    parameters: "Stitched 33 · 4k each",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitchedfull100x4k: {
    bytes: 760855674,
    label: "Stitched 100 patches · corrected 0.80 · 4k each",
    steps: "100 × 4,000",
    psnr: null,
    ssim: null,
    size: "726",
    description:
      "100 completed patches, each trained separately for 4,000 steps with corrected shared poses and supported geometry. Overlapping training contexts; one owner per output core. CPU composition preserves shape and directional color. All 100 planned trainable cells are included. The coverage manifest records 52 unsupported cells within the bounding rectangle; this does not establish complete block coverage.",
    warning: "Full planned capture · 100 trained patches · coverage holds retained",
    overview: {
      target: [0.1385544922798246, 0.22085406684364267, -0.11635085101960813],
      p: [1.9034955677834802, -2.250063438861475, 2.142773725625071],
    },
    transform: [
      0.0007084668248782071, 0.010850440086582234, -0.00025775485575713596, 0,
      -0.010635420204802163, 0.000745555771930558, 0.0021523002900053216, 0,
      0.0021647920697986114, 0.00011184542261720182, 0.010658404138336406, 0,
      -1.4901506638007045e-8, 5.219474045678463e-10, 2.4757903127788083e-9, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T09:02:47Z",
    file: "data/experiments/stitchedfull100x4k-21c3144f3507be47da070bc55af70dfe3865f6f47a7ce942d80651ff2188ac56.ply",
    parameters: "Full set · 100 patches",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralx003y016: {
    bytes: 46257065,
    label: "x003-y016 · unchanged source · 4k",
    steps: "4,000",
    psnr: "13.79",
    ssim: "0.285",
    size: "44",
    description:
      "Unchanged independently trained source patch before composition. Compare the central rows at the same camera.",
    warning: "Diagnostic source · overlapping context retained",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.17677489600974075, 0.018135162807796992, 0.07042658352363815, 0, -0.022796868233036983,
      0.18959935631906225, 0.008398801965418853, 0, -0.06905860061904057,
      -0.016166414243684618, 0.1775041115537534, 0, -0.16028612933381844, -0.04898670475761646,
      0.031895256635691344, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T15:26:24Z",
    file: "data/experiments/centralx003y016-3712b8734899d35cb55b49bb530b200518035842cf94a2ef73db52a6764b8920.ply",
    parameters: "x003-y016 · source 4k",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.012659507803618908, -0.10092621296644211, 0.0010955581674352288],
        f: [-0.7540192008018494, 0.5151228904724121, -0.40755778551101685],
        label: "Held-out 2",
      },
      {
        p: [-0.12054756283760071, -0.13756698369979858, 0.02255382388830185],
        f: [-0.9112168550491333, -0.08655059337615967, -0.402731716632843],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralx003y017: {
    bytes: 50810841,
    label: "x003-y017 · unchanged source · 4k",
    steps: "4,000",
    psnr: "12.76",
    ssim: "0.225",
    size: "48",
    description:
      "Unchanged independently trained source patch before composition. Compare the central rows at the same camera.",
    warning: "Diagnostic source · overlapping context retained",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.2891991984596124, 0.024828278166144427, 0.08384642752009658, 0, -0.026543993279628662,
      0.300952362239278, 0.0024374850393921454, 0, -0.08331916215458428, -0.009699580098772115,
      0.29025279038310664, 0, -0.3388561438681414, -0.01673056588083319, 0.07099422046678351,
      1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T15:26:30Z",
    file: "data/experiments/centralx003y017-6074a1c47ef00ab655427263895638d12a992e2d444783e99db44821af04c95f.ply",
    parameters: "x003-y017 · source 4k",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.6770405769348145, 0.10888078063726425, 0.14674073457717896],
        f: [0.677655816078186, 0.06728525459766388, -0.7322945594787598],
        label: "Held-out 2",
      },
      {
        p: [-0.2804343104362488, -0.13677933812141418, 0.05382299795746803],
        f: [-0.8956689834594727, -0.16535864770412445, -0.41283607482910156],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralx004y016: {
    bytes: 55250537,
    label: "x004-y016 · unchanged source · 4k",
    steps: "4,000",
    psnr: "14.01",
    ssim: "0.280",
    size: "53",
    description:
      "Unchanged independently trained source patch before composition. Compare the central rows at the same camera.",
    warning: "Diagnostic source · overlapping context retained",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.21618019989070636, 0.018776063156367914, 0.0170755163139129, 0, -0.012308287420102136,
      0.2056355650606047, -0.0702888327223544, 0, -0.022195038782156513, 0.06884382888272363,
      0.20529467531518752, 0, -0.20791330934973312, 0.122294124183706, 0.05247668178926859, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T15:44:02Z",
    file: "data/experiments/centralx004y016-08b1c8dd53c8662abc389f1c99bf564fe960ce8b147d03c51a16c50d5257c686.ply",
    parameters: "x004-y016 · source 4k",
    reviewViews: [
      {
        p: [-0.03624117374420166, 0.13334713876247406, 0.005352409090846777],
        f: [-0.8371286392211914, 0.3803386986255646, -0.3931390047073364],
        label: "Held-out 1",
      },
      {
        p: [-0.19454555213451385, 0.1388847976922989, 0.051474615931510925],
        f: [-0.7359862923622131, 0.5383967161178589, -0.410430371761322],
        label: "Held-out 2",
      },
      {
        p: [-0.37631335854530334, 0.11285737156867981, 0.09230265766382217],
        f: [-0.0426766462624073, 0.8311425447463989, -0.5544193387031555],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralx004y017: {
    bytes: 57693337,
    label: "x004-y017 · unchanged source · 4k",
    steps: "4,000",
    psnr: "13.53",
    ssim: "0.251",
    size: "55",
    description:
      "Unchanged independently trained source patch before composition. Compare the central rows at the same camera.",
    warning: "Diagnostic source · overlapping context retained",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.3132877272191555, 0.012018517072494402, -0.0077469989691272695, 0,
      -0.013970745619383603, 0.2934754370986554, -0.10968433438043079, 0,
      0.0030461387435742615, 0.10991537533310342, 0.29370562864821764, 0, -0.3755510213713116,
      0.12258651178394954, 0.09131102714007884, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T15:44:07Z",
    file: "data/experiments/centralx004y017-a99d34fcbd238a7efd9145a2537f9f337c76d21ac0b5525a250154b24c5382a6.ply",
    parameters: "x004-y017 · source 4k",
    reviewViews: [
      {
        p: [-0.6770405769348145, 0.10888078063726425, 0.14674073457717896],
        f: [0.677655816078186, 0.06728525459766388, -0.7322945594787598],
        label: "Held-out 1",
      },
      {
        p: [-0.19454555213451385, 0.1388847976922989, 0.051474615931510925],
        f: [-0.7359862923622131, 0.5383967161178589, -0.410430371761322],
        label: "Held-out 2",
      },
      {
        p: [-0.3466344475746155, 0.14726731181144714, 0.090151347219944],
        f: [-0.5200746655464172, 0.7244033813476562, -0.45250651240348816],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  central16slow2k: {
    bytes: 48783689,
    label: "Central 16 · slower means · 2k preview",
    steps: "2,001",
    psnr: null,
    ssim: null,
    size: "47",
    description:
      "Same admitted seeds, frames, masks and fixed cameras. Mean learning rates divided by ten. No height filter.",
    warning: "Local repair trial · visual review pending · checkpoint preview",
    overview: {
      p: [-0.34678628329686834, -0.07356780310624973, 1.3487678350278476],
      target: [-0.3467873129502728, -0.07356758529104453, 0.29637478258954375],
    },
    transform: [
      0.17677489600974075, 0.018135162807796992, 0.07042658352363815, 0, -0.022796868233036983,
      0.18959935631906225, 0.008398801965418853, 0, -0.06905860061904057,
      -0.016166414243684618, 0.1775041115537534, 0, -0.16028613886033774,
      -0.048986703229780534, 0.031895253068514845, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T16:07:38Z",
    file: "data/experiments/central16slow2k-fff0f7ef285d3a834d37c94493fc2a749a9185643ffda62bfa2f1d8f881e0258.ply",
    parameters: "Central 16 · slower means · 2k preview",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.012659507803618908, -0.10092621296644211, 0.0010955581674352288],
        f: [-0.7540192008018494, 0.5151228904724121, -0.40755778551101685],
        label: "Held-out 2",
      },
      {
        p: [-0.12054756283760071, -0.13756698369979858, 0.02255382388830185],
        f: [-0.9112168550491333, -0.08655059337615967, -0.402731716632843],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  central16scaleprobe: {
    bytes: 46077513,
    label: "Central 16 · size diagnostic · 0.5 m",
    steps: "Source 4,000",
    psnr: null,
    ssim: null,
    size: "44",
    description:
      "Unchanged source Gaussian rows except oversized rows hidden for diagnosis. Maximum standard deviation 0.5 m in the capture metric frame. No height filter and no retraining. This is a contribution probe, not an adopted repair.",
    warning: "Diagnostic only · oversized rows hidden",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.17677489600974075, 0.018135162807796992, 0.07042658352363815, 0, -0.022796868233036983,
      0.18959935631906225, 0.008398801965418853, 0, -0.06905860061904057,
      -0.016166414243684618, 0.1775041115537534, 0, -0.16028612933381844, -0.04898670475761646,
      0.031895256635691344, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T16:18:23Z",
    file: "data/experiments/central16scaleprobe-18148b238b1f40f7d2e43add81d7dbc8065cd84957d88d1090b5c14e8fa727e6.ply",
    parameters: "Size diagnostic · 0.5 m",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.012659507803618908, -0.10092621296644211, 0.0010955581674352288],
        f: [-0.7540192008018494, 0.5151228904724121, -0.40755778551101685],
        label: "Held-out 2",
      },
      {
        p: [-0.12054756283760071, -0.13756698369979858, 0.02255382388830185],
        f: [-0.9112168550491333, -0.08655059337615967, -0.402731716632843],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  central16slow4k: {
    bytes: 48469969,
    label: "Central 16 · slower means · 4k",
    steps: "4,000",
    psnr: "14.00",
    ssim: "0.311",
    size: "46",
    description:
      "Same admitted seeds, frames, masks and fixed cameras. Mean learning rates divided by ten. No height filter.",
    warning: "Local repair trial · visual review pending",
    overview: {
      p: [-0.34678628329686834, -0.07356780310624973, 1.3487678350278476],
      target: [-0.3467873129502728, -0.07356758529104453, 0.29637478258954375],
    },
    transform: [
      0.17677489600974075, 0.018135162807796992, 0.07042658352363815, 0, -0.022796868233036983,
      0.18959935631906225, 0.008398801965418853, 0, -0.06905860061904057,
      -0.016166414243684618, 0.1775041115537534, 0, -0.16028613886033774,
      -0.048986703229780534, 0.031895253068514845, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T16:13:40Z",
    file: "data/experiments/central16slow4k-47b5ccb6ba506583eec3afd75f9404868c8a93507a9de6c98fd57e89e1c26310.ply",
    parameters: "Central 16 · slower means · 4k",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.012659507803618908, -0.10092621296644211, 0.0010955581674352288],
        f: [-0.7540192008018494, 0.5151228904724121, -0.40755778551101685],
        label: "Held-out 2",
      },
      {
        p: [-0.12054756283760071, -0.13756698369979858, 0.02255382388830185],
        f: [-0.9112168550491333, -0.08655059337615967, -0.402731716632843],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralcoverage16: {
    bytes: 43130033,
    label: "Central 16 · restored seed coverage · 4k",
    steps: "4,000",
    psnr: "13.34",
    ssim: "0.225",
    size: "41",
    description:
      "Same context, fixed cameras, geometry checks and original 4,000-step recipe. Added 24 existing same-flight views; target seeds restored from 243 to 1,395.",
    warning: "Coverage repair trial · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.34167465383999795, 0.032903342412627753, 0.10277077710398877, 0, -0.03258423963276705,
      0.35677658665369794, -0.005895958413072999, 0, -0.10287239529180395,
      -0.0037236131291660812, 0.3432046553881767, 0, -0.1711762415021071, -0.04624758132801371,
      0.03605888265584405, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T18:13:20Z",
    file: "data/experiments/centralcoverage16-6d995ba7fc46f0ec13af398a031cedf6232ab1b93963622806a765591dabeaf5.ply",
    parameters: "Central 16 · coverage repair · 4k",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.012659507803618908, -0.10092621296644211, 0.0010955581674352288],
        f: [-0.7540192008018494, 0.5151228904724121, -0.40755778551101685],
        label: "Held-out 2",
      },
      {
        p: [-0.12054756283760071, -0.13756698369979858, 0.02255382388830185],
        f: [-0.9112168550491333, -0.08655059337615967, -0.402731716632843],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitchedcoverage16full4k: {
    bytes: 763545978,
    label: "Full set · central coverage repair 1 · 100 patches",
    steps: "100 × 4,000",
    psnr: null,
    ssim: null,
    size: "728",
    description:
      "Replaced x003-y016 with the 71-view coverage repair trained for 4,000 steps. All other 99 sources, ownership bounds and coverage holds are unchanged. Original full set remains available. Inspect the center at the same camera; neighboring context still under review.",
    warning: "Local repair comparison · other 99 sources preserved",
    overview: {
      target: [0.1385544922798246, 0.22085406684364267, -0.11635085101960813],
      p: [1.9034955677834802, -2.250063438861475, 2.142773725625071],
    },
    transform: [
      0.0007084668248782071, 0.010850440086582234, -0.00025775485575713596, 0,
      -0.010635420204802163, 0.000745555771930558, 0.0021523002900053216, 0,
      0.0021647920697986114, 0.00011184542261720182, 0.010658404138336406, 0,
      -1.4901506638007045e-8, 5.219474045678463e-10, 2.4757903127788083e-9, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T18:20:20Z",
    file: "data/experiments/stitchedcoverage16full4k-caed96e117c52d8e3d31443d40867086e7cd5e9d75d11998d2cecaea3a6e6845.ply",
    parameters: "Full set · central repair 1",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  centralcoverage17: {
    bytes: 43050673,
    label: "Central 17 · coverage repair · 4k",
    steps: "4,000",
    psnr: "13.22",
    ssim: "0.203",
    size: "41",
    description:
      "Same context, fixed cameras, geometry checks and original 4,000-step recipe. Added existing same-flight views; admitted diagnostic target seeds increase from 61 to 672. Three unsupported additions are removed by the unchanged 50-point image gate. Original source remains available.",
    warning: "Coverage repair trial · visual review pending",
    overview: {
      p: [0.38254295192641957, -0.22121497032532506, 0.20583627145706745],
      target: [0.13254295192641957, 0.12878502967467492, -0.11416372854293254],
    },
    transform: [
      0.32601504800615944, 0.027436460110398977, 0.08386679275842218, 0, -0.026651875822130633,
      0.3366293739179598, -0.006522295593116012, 0, -0.08411941891939559,
      -0.00032226240372665305, 0.32710245515789016, 0, -0.3053544643505068,
      -0.021444187735872117, 0.06487427253429018, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T18:49:33Z",
    file: "data/experiments/centralcoverage17-ea2e7fc1f0af566d6e26e6cc84df6b429ff99b741904c0f65e83287caa5cea48.ply",
    parameters: "Central 17 · coverage repair · 4k",
    reviewViews: [
      {
        p: [-0.2399844229221344, -0.1253381222486496, 0.02871912717819214],
        f: [-0.9234206080436707, 0.01300138235092163, -0.3835691809654236],
        label: "Held-out 1",
      },
      {
        p: [-0.6770405769348145, 0.10888078063726425, 0.14674073457717896],
        f: [0.677655816078186, 0.06728525459766388, -0.7322945594787598],
        label: "Held-out 2",
      },
      {
        p: [-0.2804343104362488, -0.13677933812141418, 0.05382299795746803],
        f: [-0.8956689834594727, -0.16535864770412445, -0.41283607482910156],
        label: "Held-out 3",
      },
    ],
    publication: "experiment",
  },
  stitchedcoveragepairfull4k: {
    bytes: 763468106,
    label: "Full set · central coverage repairs · 100 patches",
    steps: "100 × 4,000",
    psnr: null,
    ssim: null,
    size: "728",
    description:
      "Replaced x003-y016 and x003-y017 with coverage-repaired sources trained for 4,000 steps each. All other sources, ownership bounds and coverage holds are unchanged. Original full set remains available. Targeted repair comparison; general selector and end-to-end Dagster qualification remain separate.",
    warning: "Both central repairs · other 98 sources preserved",
    overview: {
      target: [0.1385544922798246, 0.22085406684364267, -0.11635085101960813],
      p: [1.9034955677834802, -2.250063438861475, 2.142773725625071],
    },
    transform: [
      0.0007084668248782071, 0.010850440086582234, -0.00025775485575713596, 0,
      -0.010635420204802163, 0.000745555771930558, 0.0021523002900053216, 0,
      0.0021647920697986114, 0.00011184542261720182, 0.010658404138336406, 0,
      -1.4901506638007045e-8, 5.219474045678463e-10, 2.4757903127788083e-9, 1,
    ],
    block: "P",
    captureDate: "2026-07-24",
    splatDate: "2026-11-19",
    splatCreatedAt: "2026-11-19T19:07:41Z",
    file: "data/published/P/2026-07-24/drone-crossgrid/bd81b1333c16f3dac8856ad58cafe397046cec1ffd4fcb1a65f24d560c0a13be/splat.ply",
    parameters: "Full set · central repair pair",
    reviewViews: [
      {
        p: [0.3192307651042938, 0.0887860506772995, -0.06351616233587265],
        f: [-0.920924961566925, 0.013258159160614014, -0.3895144760608673],
        label: "Held-out 1",
      },
      {
        p: [0.3889008164405823, 0.11986972391605377, -0.0853361189365387],
        f: [-0.9188259840011597, 0.1111556887626648, -0.37868624925613403],
        label: "Held-out 2",
      },
      {
        p: [0.22542433440685272, 0.11461423337459564, -0.06098846718668938],
        f: [-0.9171296954154968, -0.09010571241378784, -0.38827070593833923],
        label: "Held-out 3",
      },
    ],
    publication: "published",
  },
  bnorthfixed4k: {
    "bytes": 82182841,
    "label": "Drone · fixed-calibration patch",
    "steps": "4,000",
    "psnr": "14.19",
    "ssim": "0.146",
    "size": "78.4",
    "block": "B North",
    "captureDate": "2026-07-13",
    "splatDate": "2026-11-20",
    "splatCreatedAt": "2026-11-20T16:53:02Z",
    "file": "data/experiments/bnorthfixed4k-9e6a0b04216490fa286167bb3f0c9fa7ee70c68dcfc88a3072d98bbfad517873.ply",
    "parameters": "Drone · fixed calibration · 4k",
    "publication": "experiment",
    "description": "Local patch trained with fixed camera poses, 39 training images and four held-out images. The export contains 331,376 Gaussians.",
    "warning": "Local patch · visual review pending",
    "cameraFrame": "bnorth-jul13-fixed-patch",
    "overview": {
      "p": [
        1.5,
        -1.8,
        1.45
      ],
      "target": [
        0.0408,
        0.0702,
        -0.2787
      ]
    },
    "reviewViews": [
      {
        "p": [
          0.1,
          -0.5,
          2.9
        ],
        "f": [
          -0.2368,
          2.2808,
          -12.7148
        ],
        "label": "High angle"
      },
      {
        "p": [
          -1.5,
          -1.75,
          0.85
        ],
        "f": [
          6.1632,
          7.2808,
          -4.5148
        ],
        "label": "Side angle"
      },
      {
        "p": [
          -1.4,
          1.75,
          1.1
        ],
        "f": [
          5.7632,
          -6.7192,
          -5.5148
        ],
        "label": "Opposite angle"
      }
    ]
  },
};
export const defaultModel = "stitchedcoveragepairfull4k";
export const includeDiagnostics = false;
