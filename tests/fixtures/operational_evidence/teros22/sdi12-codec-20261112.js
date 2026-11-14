function decodeUplink(input) {
    // IHV_DRAGINO_HISTORY_V1
    if (input.fPort === 3) {
        return {data: decodeIhvDraginoHistory(input.bytes, input.variables)};
    }
    // IHV: only decode documented live-data and status ports.
    if (input.fPort !== 2 && input.fPort !== 5 && input.fPort !== 100) {
        return { data: {} };
    }
        return { 
            data: Decode(input.fPort, input.bytes, input.variables)
        };   
}
function Decode(fPort, bytes, variables) {
  if(fPort==5)
  {
  	var freq_band;
  	var sub_band;
    var sensor;
    
    if(bytes[0]==0x17)
      sensor= "SDI12-LS";
      
	  var firm_ver= (bytes[1]&0x0f)+'.'+(bytes[2]>>4&0x0f)+'.'+(bytes[2]&0x0f);
	  
    if(bytes[3]==0x01)
        freq_band="EU868";
  	else if(bytes[3]==0x02)
        freq_band="US915";
  	else if(bytes[3]==0x03)
        freq_band="IN865";
  	else if(bytes[3]==0x04)
        freq_band="AU915";
  	else if(bytes[3]==0x05)
        freq_band="KZ865";
  	else if(bytes[3]==0x06)
        freq_band="RU864";
  	else if(bytes[3]==0x07)
        freq_band="AS923";
  	else if(bytes[3]==0x08)
        freq_band="AS923_1";
  	else if(bytes[3]==0x09)
        freq_band="AS923_2";
  	else if(bytes[3]==0x0A)
        freq_band="AS923_3";
  	else if(bytes[3]==0x0F)
        freq_band="AS923_4";
  	else if(bytes[3]==0x0B)
        freq_band="CN470";
  	else if(bytes[3]==0x0C)
        freq_band="EU433";
  	else if(bytes[3]==0x0D)
        freq_band="KR920";
  	else if(bytes[3]==0x0E)
        freq_band="MA869";
  	
    if(bytes[4]==0xff)
      sub_band="NULL";
	  else
      sub_band=bytes[4];

    var bat= (bytes[5]<<8 | bytes[6])/1000;
    
  	return {
  	  SENSOR_MODEL:sensor,
      FIRMWARE_VERSION:firm_ver,
      FREQUENCY_BAND:freq_band,
      SUB_BAND:sub_band,
      BAT:bat,
  	}
  }
  else if(fPort==100)
  {
      var datas_sum={};
      for(var j=0;j<bytes.length;j++)
      {
        var datas= String.fromCharCode(bytes[j]);
        if(j=='0')
          datas_sum.datas_sum=datas;
        else
          datas_sum.datas_sum+=datas;
      }
      
      return datas_sum;
  }
  else  
  {
      var decode={};
      var first=0;
      decode.EXTI_Trigger= (bytes[0] & 0x80)? "TRUE":"FALSE";  
      decode.BatV= ((bytes[0]<<8 | bytes[1])&0x7FFF)/1000;
      // IHV: 7.2 V is an observed invalid battery sentinel.
      if (decode.BatV === 7.2) {
        delete decode.BatV;
      }
      decode.Payver= bytes[2];
      for(var i=3;i<bytes.length;i++)
      {
        var data= String.fromCharCode(bytes[i]);
        if(bytes[i]>=0xF0)
        {
          i=i+1;
        }
        else if(((bytes[i]==0x0D)||(bytes[i]==0x0A))||(bytes[i]>=0x20)&&(bytes[i]<=0x7E))
        {
          if(first===0)
          {
            decode.data_sum=data;
            first=1;
          }
          else
          {
           decode.data_sum+=data;
          }
        }
      }
	  decode.Node_type="SDI12-LS";
      return decode;   
  }
  
}

function decodeIhvDraginoHistory(bytes, variables) {
    var history = [];
    for (var offset = 0; offset < bytes.length;) {
        if (bytes.length - offset < 5) throw new Error("incomplete SDI history header");
        var time = ((bytes[offset] * 0x1000000) + (bytes[offset + 1] << 16) +
            (bytes[offset + 2] << 8) + bytes[offset + 3]) * 1000;
        var length = bytes[offset + 4];
        var end = offset + 5 + length;
        if (!time || length < 3 || length > 58 || end > bytes.length)
            throw new Error("invalid SDI history entry");
        var body = bytes.slice(offset + 5, end);
        if (body[2] !== 1 || body.length < 6 || body[3] !== 0xF1 ||
            body[4] !== body.length - 5)
            throw new Error("invalid SDI history F1 response");
        for (var index = 5; index < body.length; index++) {
            var character = body[index];
            if (character !== 9 && character !== 10 && character !== 13 &&
                (character < 32 || character > 126))
                throw new Error("invalid SDI history response character");
        }
        history.push({timestamp_ms: time, values: Decode(2, body, variables)});
        offset = end;
    }
    if (!history.length) throw new Error("empty SDI history");
    return {history: history};
}
