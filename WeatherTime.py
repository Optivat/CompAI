import openmeteo_requests
import pandas as pd
import requests_cache
from retry_requests import retry
import pytz
from datetime import datetime

class WeatherTimeService:
    def __init__(self):
        # Setup the Open-Meteo API client with cache and retry on error
        cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
        retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
        self.openmeteo = openmeteo_requests.Client(session=retry_session)

        # Merced, CA coordinates
        self.merced_coords = {"lat": 37.3022, "lon": -120.483}

    def get_current_time(self):
        """Get current time in Merced, CA (Pacific Time)"""
        pacific_tz = pytz.timezone('America/Los_Angeles')
        current_time = datetime.now(pacific_tz)
        return current_time.strftime("%Y-%m-%d %H:%M:%S %Z")

    def get_current_weather(self):
        """Get current weather for Merced, CA"""
        try:
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": self.merced_coords["lat"],
                "longitude": self.merced_coords["lon"],
                "current": ["temperature_2m", "relative_humidity_2m", "apparent_temperature", "precipitation", "weather_code"],
                "timezone": "America/Los_Angeles",
                "temperature_unit": "fahrenheit"
            }

            responses = self.openmeteo.weather_api(url, params=params)
            response = responses[0]

            current = response.Current()
            current_temp = current.Variables(0).Value()
            current_humidity = current.Variables(1).Value()
            current_apparent_temp = current.Variables(2).Value()
            current_precipitation = current.Variables(3).Value()
            weather_code = current.Variables(4).Value()

            # Convert weather code to description
            weather_desc = self._get_weather_description(weather_code)

            return f"Current weather in Merced: {current_temp:.1f}°F (feels like {current_apparent_temp:.1f}°F), {weather_desc}, humidity {current_humidity:.0f}%, precipitation {current_precipitation:.1f}mm"

        except Exception as e:
            return f"Unable to fetch weather data: {str(e)}"

    def get_hourly_forecast(self, hours=12):
        """Get hourly forecast for the next few hours"""
        try:
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": self.merced_coords["lat"],
                "longitude": self.merced_coords["lon"],
                "hourly": ["temperature_2m", "precipitation_probability", "weather_code"],
                "timezone": "America/Los_Angeles",
                "temperature_unit": "fahrenheit",
                "forecast_hours": hours
            }

            responses = self.openmeteo.weather_api(url, params=params)
            response = responses[0]

            hourly = response.Hourly()
            hourly_temperature = hourly.Variables(0).ValuesAsNumpy()
            hourly_precipitation_prob = hourly.Variables(1).ValuesAsNumpy()
            hourly_weather_code = hourly.Variables(2).ValuesAsNumpy()

            # Get timestamps
            hourly_data = {"date": pd.date_range(
                start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
                end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
                freq=pd.Timedelta(seconds=hourly.Interval()),
                inclusive="left"
            )}

            forecast_summary = f"Next {hours} hour forecast for Merced:\n"
            for i in range(min(hours, len(hourly_temperature))):
                time_str = hourly_data["date"][i].strftime("%H:%M")
                temp = hourly_temperature[i]
                precip_prob = hourly_precipitation_prob[i]
                weather_desc = self._get_weather_description(hourly_weather_code[i])
                forecast_summary += f"{time_str}: {temp:.1f}°F, {weather_desc}, {precip_prob:.0f}% rain\n"

            return forecast_summary.strip()

        except Exception as e:
            return f"Unable to fetch forecast data: {str(e)}"

    def get_daily_forecast(self, days=3):
        """Get daily forecast for the next few days"""
        try:
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": self.merced_coords["lat"],
                "longitude": self.merced_coords["lon"],
                "daily": ["temperature_2m_max", "temperature_2m_min", "precipitation_probability_max", "weather_code"],
                "timezone": "America/Los_Angeles",
                "temperature_unit": "fahrenheit",
                "forecast_days": days
            }

            responses = self.openmeteo.weather_api(url, params=params)
            response = responses[0]

            daily = response.Daily()
            daily_temp_max = daily.Variables(0).ValuesAsNumpy()
            daily_temp_min = daily.Variables(1).ValuesAsNumpy()
            daily_precip_prob = daily.Variables(2).ValuesAsNumpy()
            daily_weather_code = daily.Variables(3).ValuesAsNumpy()

            # Get timestamps
            daily_data = {"date": pd.date_range(
                start=pd.to_datetime(daily.Time(), unit="s", utc=True),
                end=pd.to_datetime(daily.TimeEnd(), unit="s", utc=True),
                freq=pd.Timedelta(seconds=daily.Interval()),
                inclusive="left"
            )}

            forecast_summary = f"Next {days} day forecast for Merced:\n"
            for i in range(min(days, len(daily_temp_max))):
                date_str = daily_data["date"][i].strftime("%m/%d")
                temp_max = daily_temp_max[i]
                temp_min = daily_temp_min[i]
                precip_prob = daily_precip_prob[i]
                weather_desc = self._get_weather_description(daily_weather_code[i])
                forecast_summary += f"{date_str}: {temp_max:.1f}°F/{temp_min:.1f}°F, {weather_desc}, {precip_prob:.0f}% rain\n"

            return forecast_summary.strip()

        except Exception as e:
            return f"Unable to fetch forecast data: {str(e)}"

    def _get_weather_description(self, code):
        """Convert weather code to human readable description"""
        weather_codes = {
            0: "Clear sky",
            1: "Mainly clear",
            2: "Partly cloudy",
            3: "Overcast",
            45: "Fog",
            48: "Depositing rime fog",
            51: "Light drizzle",
            53: "Moderate drizzle",
            55: "Dense drizzle",
            56: "Light freezing drizzle",
            57: "Dense freezing drizzle",
            61: "Slight rain",
            63: "Moderate rain",
            65: "Heavy rain",
            66: "Light freezing rain",
            67: "Heavy freezing rain",
            71: "Slight snow",
            73: "Moderate snow",
            75: "Heavy snow",
            77: "Snow grains",
            80: "Slight rain showers",
            81: "Moderate rain showers",
            82: "Violent rain showers",
            85: "Slight snow showers",
            86: "Heavy snow showers",
            95: "Thunderstorm",
            96: "Thunderstorm with slight hail",
            99: "Thunderstorm with heavy hail"
        }
        return weather_codes.get(int(code), "Unknown weather")

    def get_comprehensive_info(self):
        """Get current time, weather, and short forecast"""
        current_time = self.get_current_time()
        current_weather = self.get_current_weather()
        short_forecast = self.get_hourly_forecast(6)

        return f"{current_time}\n{current_weather}\n\n{short_forecast}"
