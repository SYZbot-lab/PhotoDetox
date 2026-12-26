import Foundation
import Vision
import ImageIO
import AppKit
import CoreImage

// Private, local JSON-lines worker. It has no Photos dependency, paths, network,
// or file writers. No recognized words or barcode contents leave this process.
typealias Output = [String:Any]
enum WorkerError: Error { case missingResult }

func emit(_ result: Output) {
    let output = (try? JSONSerialization.data(withJSONObject: result, options: [.sortedKeys, .withoutEscapingSlashes]))
        ?? Data("{\"error\":\"json\"}".utf8)
    FileHandle.standardOutput.write(output + Data([10]))
}


// A sequential worker returns one result per input, in order. Each job uses a
// fresh handler and offloads model execution to Vision's selected compute device.
// Keep the model request hot for long runs. Keep no previous results externally.
private let featureRequest: VNGenerateImageFeaturePrintRequest = {
    let r = VNGenerateImageFeaturePrintRequest()
    r.revision = VNGenerateImageFeaturePrintRequestRevision2
    r.imageCropAndScaleOption = .scaleFit
    return r
}()

func photo(_ image: CGImage) throws -> Output {
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([featureRequest])
    guard let feature = featureRequest.results?.first as? VNFeaturePrintObservation,
          feature.elementCount == 768, feature.elementType == .float,
          feature.data.count == 768 * MemoryLayout<Float>.stride else {
        throw WorkerError.missingResult
    }
    return ["feature": feature.data.base64EncodedString()]
}

func quality(_ image: CGImage) throws -> Output {
    let score = VNCalculateImageAestheticsScoresRequest()
    let faces = VNDetectFaceCaptureQualityRequest()
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([score, faces])
    guard let quality = score.results?.first, quality.overallScore.isFinite else {
        throw WorkerError.missingResult
    }
    let observations = faces.results ?? []
    let faceScores = observations.compactMap { $0.faceCaptureQuality }.filter { $0.isFinite }
    var result: Output = [
        "aesthetic": quality.overallScore,
        "utility": quality.isUtility,
        "faces": observations.count,
        "faceQuality": NSNull()
    ]
    if let minScore = faceScores.min() { result["faceQuality"] = minScore }
    return result
}

// Retention signals win even for mixed content. A time-sensitive category is
// not a judgement that an item has expired. Keep uncertain cases unclassified.
let retentionSignals: [(String,[String])] = [
    ("证件与账户", ["身份证","驾驶证","居住证","信用卡","护照","银行卡","证件号","签证","密码重置","恢复密钥","恢复代码","助记词","备份码","开户行","账号安全","账户安全","passport","recoverykey","backupcode","recoverycode","seedphrase","identitycard","accountsecurity"]),
    ("票据与支付", ["发票","报销","增值税","税号","凭证","收据","转账","交易成功","交易单号","付款","支付成功","支付金额","收款","账单","退款","银行","余额","财付通","invoice","receipt","transactionid","bankaccount","payment","billto","reimbursement"]),
    ("医疗与预约", ["门诊","就诊","挂号","体检","病历","处方","检验科","就医","复诊","医生","医院","预约","hospital","clinic","appointment"]),
    ("合同与文件", ["协议","合同","报价单","授权书","保密","签署","签章","盖章","备忘录","会议纪要","contract","agreement","confidential","signature"]),
    ("行程与门票", ["火车票","登机","航班","12306","车票","高铁","乘车","行程","酒店","机票","候机","门票","电子票","座位号","入场券","演唱会","预订","订座","出发地","目的地","导航","boardingpass","flight","itinerary","booking","ticket","hotel","reservation"]),
    ("工作与技术资料", ["项目","会议","嘉宾","方案","汇报","同事","预算","排期","合作","报价","策划","营销","研发","简报","客户","邀请函","飞书","腾讯文档","钉钉","企业微信","robot","humanoid","embodied","research","arxiv","github","developer","openai","meeting","project","marketing","pressrelease","proposal","slack","roadmap","notion","keynote","powerpoint","deadline","conference","workspace","linkedin","outlook","gmail","chatgpt"]),
    ("聊天与沟通", ["聊天","发送消息","条未读","撤回了","撤回一条","拍了拍","加入群聊","群公告","通讯录","微信","语音通话","朋友圈","添加好友","回复消息","发消息","已送达","私信","wechat","whatsapp","telegram","imessage","messenger","directmessage","sendamessage","sendmessage"]),
    ("购物与订单", ["订单","下单","待发货","确认收货","购物车","商品详情","立即购买","加入购物车","优惠券","运单号","快递单号","实付","合计金额","淘宝","京东","拼多多","orderdetails","orderid","ordernumber","addtocart","shoppingcart","buynow","checkout","trackingnumber"])
]
let readingSignals = ["公众号","阅读全文","阅读原文","收藏","浏览器","小红书","赞同","知乎","笔记","博主","评论","推荐关注","网址","文章","教程","配方","食谱","攻略","摘要","链接","http://","https://","www.","wikipedia","substack","medium.com","reddit","tutorial"]
let temporarySignals: [(String,[String])] = [
    ("取件与取餐码", ["取件码","取货码","取餐码","取件密码","取件编号","取餐号","取货密码","pickupcode","collectioncode"]),
    ("一次性验证码", ["验证码","动态口令","动态密码","verificationcode","one-timecode","onetimecode","one-timepassword","login code","短信校验码"])
]
func classify(_ candidates: [VNRecognizedText], qr: Bool, barcode: Bool) -> (String,String) {
    if qr { return ("protect", "含二维码") }
    if barcode { return ("protect", "含条形码") }
    func norm(_ s:String) -> String {
        return String(s.lowercased().filter { !$0.isWhitespace })
    }
    let lines = candidates.map { (norm($0.string), $0.confidence) }
    let all = lines.map { $0.0 }.joined(separator:"\n")
    func has(_ words:[String]) -> Bool { words.contains { all.contains(norm($0)) } }
    for (category, words) in retentionSignals where has(words) {
        return ("protect", category)
    }
    if has(readingSignals) { return ("uncertain", "网页与参考资料") }
    if lines.isEmpty { return ("uncertain","未识别到文字") }
    // Strict rules for potential short-lived codes. Long or unclear mixed pages
    // remain undecided. No digit, code or section of text is returned.
    let confident = lines.filter {$0.1 >= 0.45}.map {$0.0}.joined(separator:"\n")
    if lines.count <= 14, all.count <= 230,
       confident.filter({$0.isNumber}).count >= 3,
       !lines.contains(where: { $0.0.count >= 5 && $0.1 < 0.35 }) {
        for (category, words) in temporarySignals where words.contains(where: {confident.contains(norm($0))}) {
            return ("temporary", category)
        }
    }
    return ("uncertain","其他截图")
}

func screen(_ image: CGImage) throws -> Output {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans","en-US"]
    request.usesLanguageCorrection = true
    request.minimumTextHeight = 0.006
    let codes = VNDetectBarcodesRequest()
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request,codes])
    let candidates = (request.results ?? []).compactMap { $0.topCandidates(1).first }
    let foundCodes = codes.results ?? []
    let qr = foundCodes.contains { $0.symbology == .qr || $0.symbology == .microQR }
    let (label,category) = classify(candidates, qr:qr, barcode:!foundCodes.isEmpty)
    return ["label":label, "category":category, "lines":candidates.count,"qr":qr]
}

func analyzeLine(_ line: String) -> Output {
    guard line.utf8.count < 12_000_000,
          let input = try? JSONSerialization.jsonObject(with:Data(line.utf8)) as? [String:Any],
          let mode=input["mode"] as? String, ["photo","screen","quality"].contains(mode),
          let encoded=input["data"] as? String, let data=Data(base64Encoded:encoded),
          let source=CGImageSourceCreateWithData(data as CFData,nil),
          let props=CGImageSourceCopyPropertiesAtIndex(source,0,nil) as? [CFString:Any],
          let width=props[kCGImagePropertyPixelWidth] as? Int, let height=props[kCGImagePropertyPixelHeight] as? Int,
          (1...32768).contains(width), (1...32768).contains(height), width*height <= 60_000_000,
          let image=CGImageSourceCreateThumbnailAtIndex(source,0,[
            kCGImageSourceCreateThumbnailFromImageAlways:true,
            kCGImageSourceCreateThumbnailWithTransform:true,
            kCGImageSourceThumbnailMaxPixelSize:mode == "screen" ? 2200 : (mode == "photo" ? 768 : 1700)
          ] as CFDictionary) else {return ["error":"decode"]}
    do {
        switch mode {
        case "photo": return try photo(image)
        case "quality": return try quality(image)
        default: return try screen(image)
        }
    }
    catch {return ["error":"analysis"]}
}

func selfTest() {
    func testImage(_ text: String, wantQR: Bool) -> CGImage {
        let canvas=NSImage(size:NSSize(width:900,height:400))
        canvas.lockFocus()
        NSColor.white.setFill()
        NSRect(x:0,y:0,width:900,height:400).fill()
        (text as NSString).draw(at:NSPoint(x:34,y:186),withAttributes:[.font:NSFont.systemFont(ofSize:34),.foregroundColor:NSColor.black])
        if wantQR, let f=CIFilter(name:"CIQRCodeGenerator", parameters:["inputMessage":Data("sample".utf8)]),
           let image=f.outputImage?.transformed(by:CGAffineTransform(scaleX:8,y:8)),
           let cg=CIContext(options:[.useSoftwareRenderer:true]).createCGImage(image, from:image.extent) {
            NSImage(cgImage:cg,size:.zero).draw(in:NSRect(x:390,y:82,width:240,height:240))
        }
        canvas.unlockFocus()
        return canvas.cgImage(forProposedRect:nil,context:nil,hints:nil)!
    }
    let tests:[(String,Bool,String)] = [
       ("项目工作会议", false,"protect"), ("支付成功 发票 1234 取件码",false,"protect"),
       ("快递取件码 1234",false,"temporary"), ("Verification code 123456",false,"temporary"),
       ("天气预报",false,"uncertain"), ("",true,"protect"), ("",false,"uncertain")]
    for (i,item) in tests.enumerated() {
        autoreleasepool {
            let img=testImage(item.0,wantQR:item.1)
            let bmp=NSBitmapImageRep(cgImage:img).representation(using:.jpeg,properties:[:])!
            func check(_ mode:String) -> Output {
                let request="{\"mode\":\"\(mode)\",\"data\":\"\(bmp.base64EncodedString())\"}"
                return analyzeLine(request)
            }
            var r=check("screen")
            r["test"]=i
            r["pass"]=r["label"] as? String == item.2 && r["qr"] as? Bool == item.1
            emit(r)
            if i==0 {
                var p=check("photo")
                let feature=p.removeValue(forKey:"feature") as? String ?? ""
                p["pass"]=Data(base64Encoded:feature)?.count==768*4 && p.isEmpty
                p["mode"]="photo"
                emit(p)
                var q=check("quality")
                q["pass"]=q["faceQuality"] is NSNull && q["faces"] as? Int == 0 && q["feature"] == nil && q["aesthetic"] != nil
                q["mode"]="quality"
                emit(q)
            }
        }
    }
}
if CommandLine.arguments.contains("--self-test") {
    selfTest()
} else {
    while let line=readLine() {
        autoreleasepool {emit(analyzeLine(line))}
    }
}
